import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { PGlite } from "@electric-sql/pglite";

// Real PostgreSQL policies, disposable substitutes for Supabase's Auth schema.
test("applications enforce ownership even without FastAPI filters", async (t) => {
  const db = new PGlite();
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
  const migration = new URL("../../migrations/0001_applications.sql", import.meta.url);
  await db.exec(await readFile(migration, "utf8"));
  const query = (sql, ...args) => db.query(sql, args);
  const login = (sub, is_anonymous = false) => query(
    "select set_config('request.jwt.claims', $1, false)",
    JSON.stringify({ sub, is_anonymous }),
  );
  const insert = "insert into applications(company,position,job_description) values ('Fixture','Intern','Testing') returning *";
  const list = "select * from applications";
  await db.exec("set role anon");
  for (const sql of [list, insert, "update applications set notes='x'", "delete from applications"]) {
    await assert.rejects(query(sql), { code: "42501" });
  }
  await db.exec("set role authenticated");
  await login(a);
  const [first] = (await query(insert)).rows;
  assert.equal(first.user_id, a);
  assert.equal(first.status, "saved");
  await login(b);
  assert.deepEqual((await query(list)).rows, []);
  await assert.rejects(query("insert into applications(user_id,company,position,job_description) values ($1,'X','Y','Z')", a), {code:"42501"});
  await assert.rejects(query(insert.replace("'Fixture'", "' '")), {code:"23514"});
  const [second] = (await query(insert)).rows;
  assert.equal(second.user_id, b);
  await assert.rejects(query("update applications set user_id=$1", a), {code:"42501"});
  await assert.rejects(query("update applications set status='unknown'"), {code:"23514"});
  assert.equal((await query("update applications set notes='blocked' where id=$1", first.id)).affectedRows, 0);
  assert.equal((await query("delete from applications where id=$1", first.id)).affectedRows, 0);
  const [updated] = (await query("update applications set status='applied' returning *")).rows;
  assert.equal(updated.id, second.id);
  assert.equal(updated.status, "applied");
  assert.ok(updated.updated_at >= second.updated_at);
  assert.equal((await query("delete from applications")).affectedRows, 1);
  await t.test("missing is_anonymous denies all CRUD even for the owner", async () => {
    await query("select set_config('request.jwt.claims', $1, false)", JSON.stringify({ sub: a }));
    assert.deepEqual((await query(list)).rows, []);
    await assert.rejects(query(insert), { code: "42501" });
    assert.equal((await query("update applications set notes='blocked'")).affectedRows, 0);
    assert.equal((await query("delete from applications")).affectedRows, 0);
  });
  await login(a, true);
  assert.deepEqual((await query(list)).rows, []);
  await assert.rejects(query(insert), {code:"42501"});
  await login(a);
  assert.deepEqual((await query(list)).rows, [first]);
  await db.exec("reset role");
  await query("delete from auth.users where id=$1", a);
  assert.deepEqual((await query(list)).rows, []);
});
