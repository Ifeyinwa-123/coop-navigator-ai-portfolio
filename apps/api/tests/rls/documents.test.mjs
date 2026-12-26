import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { PGlite } from "@electric-sql/pglite";
import { vector } from "@electric-sql/pglite-pgvector";

test("private documents, atomic ingestion, cosine ranking and cascade", async (t) => {
  const db = new PGlite({ extensions: { vector } });
  t.after(() => db.close());
  const a = randomUUID(), b = randomUUID();
  await db.exec(`
    create role anon;
    create role authenticated;
    create schema auth;
    create table auth.users(id uuid primary key);
    insert into auth.users values ('${a}'), ('${b}');
    create function auth.jwt() returns jsonb language sql stable as $$
      select current_setting('request.jwt.claims', true)::jsonb
    $$;
    create function auth.uid() returns uuid language sql stable as $$
      select (auth.jwt()->>'sub')::uuid
    $$;
    grant usage on schema auth, public to authenticated, anon;
  `);
  for (const name of ["0001_applications", "0002_documents"]) {
    await db.exec(await readFile(new URL("../../migrations/" + name + ".sql", import.meta.url), "utf8"));
  }
  const query = async (sql, ...args) => (await db.query(sql, args)).rows;
  const login = (sub, is_anonymous) => query(
    "select set_config('request.jwt.claims', $1, false)", JSON.stringify({sub, is_anonymous}));
  const unit = (index) => Array.from({length:1536}, (_,i) => Number(i === index));
  const chunks = [1,0,2,3,4,5].map(i => ({page:i+1, content:"Synthetic "+i, embedding:unit(i)}));
  const legacy = (parts) => query("select public.ingest_document('test.pdf',$1) as doc", JSON.stringify(parts));
  const ingest = async (parts, owner = a) => db.transaction(async tx => {
    await tx.exec("set local role coop_ingestor");
    await tx.query("select set_config('rag.verified_owner', $1, true)", [owner]);
    return (await tx.query("select rag.ingest_document('test.pdf',$1) as doc", [JSON.stringify(parts)])).rows;
  });
  const search = (id) => query("select * from match_document($1,$2)", id, JSON.stringify(unit(0)));
  const list = () => query("select * from list_documents(20,null,null)");
  const remove = (id) => query("select delete_document($1) as deleted",id);
  await db.exec("set role anon");
  await assert.rejects(list(), {code:"42501"});
  await assert.rejects(legacy(chunks), {code:"42501"});
  await assert.rejects(search(randomUUID()), {code:"42501"});
  await assert.rejects(remove(randomUUID()), {code:"42501"});
  await assert.rejects(query("select get_document($1)",randomUUID()), {code:"42501"});
  await db.exec("set role authenticated");
  await login(a,false);
  await assert.rejects(legacy(chunks), {code:"42501"});
  await db.exec("reset role; grant execute on function public.ingest_document(text,jsonb) to authenticated; set role authenticated");
  // Upgrade a project with a previous pilot grant and a pre-existing row.
  const [{doc:old}] = await legacy(chunks);
  await db.exec("reset role");
  await db.exec(await readFile(new URL("../../migrations/0003_secure_ingestion.sql", import.meta.url), "utf8"));
  await t.test("no public route, direct inserts or private RPC for clients", async () => {
    for (const role of ["anon","authenticated"]) {
      await db.exec("set role " + role);
      await assert.rejects(legacy(chunks), {code:"42883"});
      await assert.rejects(query("select rag.ingest_document('test.pdf',$1)", JSON.stringify(chunks)), {code:"42501"});
      await assert.rejects(query("insert into rag.documents (filename,chunk_count) values ('x.pdf',1)"), {code:"42501"});
    }
    assert.deepEqual(await remove(old.id), [{deleted:true}]);
    await db.exec("set role coop_ingestor");
    await assert.rejects(query("select rag.ingest_document('test.pdf',$1)", JSON.stringify(chunks)), {code:"42501"});
    await assert.rejects(query("select content from rag.document_chunks"), {code:"42501"});
    await assert.rejects(query("delete from rag.documents"), {code:"42501"});
    await db.exec("set role authenticated");
  });
  await t.test("reject malformed, oversized and partial batches with no residue", async () => {
    const full = {...chunks[0], content:"x".repeat(1800)};
    for (const payload of [
      [], [chunks[0], {...full,embedding:[1]}], [{...full,content:full.content+"x"}],
      Array(28).fill(full), Array(51).fill(chunks[0]),
      [{...full, junk:"x".repeat(4200000)}],
    ]) await assert.rejects(ingest(payload), {code:"22023"});
    await assert.rejects(ingest([full, {...full,page:21}]), {code:"23514"});
    assert.deepEqual(await list(), []);
    assert.deepEqual(await query("select * from rag.document_chunks"), []);
    const [{doc:boundary}] = await ingest([...Array(27).fill(full), {...full,content:"y".repeat(1400)}]);
    await assert.rejects(query("insert into rag.document_chunks (document_id,chunk_index,page,content,embedding) values ($1,28,1,'more',$2)",boundary.id,JSON.stringify(unit(0))),{code:"42501"});
    await remove(boundary.id);
  });
  await t.test("reject invalid vectors even when no matching row exists", async () => {
    for (const v of [null,[1],Array(1537).fill(1),Array(1536).fill(0)]) {
      await assert.rejects(query("select * from match_document($1,$2)", randomUUID(),
        v === null ? null : JSON.stringify(v)), {code:"22023"});
    }
  });
  assert.deepEqual(await list(), []);
  const [{doc}] = await ingest(chunks);
  assert.equal(doc.chunk_count, 6);
  assert.equal((await list())[0].id, doc.id);
  const hits = await search(doc.id);
  assert.equal(hits.length, 5);
  assert.equal(hits[0].chunk_index, 1);
  assert.equal(hits[0].similarity, 1);
  for (const [sub, claim] of [[a,true],[a,undefined],[b,false]]) {
    await login(sub,claim);
    assert.deepEqual(await list(), []);
    assert.deepEqual(await query("select * from rag.document_chunks"), []);
    assert.deepEqual(await search(doc.id), []);
    assert.deepEqual(await remove(doc.id), [{deleted:false}]);
    assert.deepEqual(await query("select get_document($1) as doc",doc.id), [{doc:null}]);
    if (sub === a) await assert.rejects(legacy(chunks), {code:"42883"});
  }
  await assert.rejects(query("insert into rag.document_chunks (document_id,chunk_index,page,content,embedding) values ($1,9,1,'foreign',$2)",doc.id,JSON.stringify(unit(0))),{code:"42501"});
  await login(a,false);
  assert.deepEqual(await remove(doc.id), [{deleted:true}]);
  await t.test("quota is per owner and slots are reusable", async () => {
    for (let i = 0; i < 10; i++) await ingest([chunks[0]]);
    await assert.rejects(ingest([chunks[0]]), {code:"PT409"});
    assert.equal((await list()).length, 10);
    await login(b,false);
    const [{doc:other}] = await ingest([chunks[0]], b);
    assert.equal((await list()).length, 1);
    await remove(other.id);
    await login(a,false);
    await remove((await list())[0].id);
    await ingest([chunks[0]]);
    for (const d of await list()) await remove(d.id);
  });
  await db.exec("reset role");
  assert.deepEqual(await query("select * from rag.document_chunks"), []);
  assert.deepEqual(await query("select * from rag.documents"), []);
});
