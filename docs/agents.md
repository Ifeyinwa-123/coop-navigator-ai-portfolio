# LangGraph for co-op and internship applications

## Phase 1 implementation

[POST /api/v1/agents/run](api-contract.md#agent-workflows) runs a LangGraph StateGraph once per authenticated request. The existing [job match endpoint](rag.md) remains available independently. The student retains control of [tracker changes](api-contract.md#applications).

1. Resolve one saved application and any required document with the verified session. Reject invalid selections before starting the graph. Keep the session in a server-side retrieval closure.
2. Coordinator routes the explicit mode. A single specialist ends after its own work. Review runs Career → Interview → Application exactly once. No text can select a route or add a tool.
3. Career embeds the job and searches the selected document. The same cosine cutoff and verbatim checks as job matching apply. Without usable hits, skip Career generation and mark insufficient evidence. A review can continue with general role preparation. Unverified requirements never establish student experience.
4. Interview uses the posting and, for review, validated Career qualifications and gaps. It produces technical and behavioural questions plus practice objectives. For full reviews, check for a hypothetical question that names at least one unverified requirement found in the posting. If the model covers a gap only in its objectives or assumes prior experience, use a locally generated hypothetical question without another model call. Ignore the missing-evidence notice. Application orders preparation steps from the saved status and dates, incorporating upstream findings when present. No agent writes to the tracker.
   Validate both questions and practice objectives. Keep narrow historical prompts supported by cited actions, rewrite unsupported history as hypothetical practice and discard suspect objectives. Substitute safe objectives if none remain. These wording checks cannot prove semantic accuracy. No additional model call is used.
5. Recheck the document and application revision before returning. Return only validated sections and agent names, statuses and durations. Discard the request state after completion.

The typed state carries a Context with the mode and validated snapshots, optional Report, Interview and Plan outputs, and Trace entries. The service creates no conversation, checkpoint or cross-user memory. External LangSmith tracing is disabled around execution. No model has database, browsing or submission tools. The backend treats model-generated text as untrusted even after schema validation.

Execution has a four-node ceiling, a 30-second deadline and a separate four-attempt provider guard shared across child tasks. Normal review uses one embedding request and two structured generations at most. There are no automatic repairs or retries. Stop on errors without returning partial results. The normal upload gate remains closed.

## Future conversation design

The remaining sections describe planned multi-turn chat and ranking. Their selection arrays, history, auto classification, repair policy and larger step budget do not apply to the Phase 1 endpoint.

## Routing

1. Verify the session, thread and every selected resource before model calls. Reject foreign IDs with 404. Load authorized snapshots and validate [selection counts](api-contract.md#wire-types).
2. The coordinator honors explicit mode. In auto, multiple applications select Application. Otherwise prefer a clear new intent, then a pending interview answer, then one constrained classification. Ask one clarification if uncertain. For mixed intent suggest explicit review or ask which task to do first.
3. Simple path runs coordinator → optional retrieval → one specialist → validation → END. No specialist delegates. Missing context prompts a question.
4. Explicit review runs coordinator → résumé retrieval → Career → Interview → Application → deterministic assembly → validation → END. Require one saved posting and one résumé. Return one coordinator message with three labeled sections. Review prompts do not start live interview practice.

## Specialist responsibilities

- **Career Agent** extracts required and preferred qualifications from a saved or pasted posting. Map each to cited résumé evidence or mark it unverified. Suggest truthful résumé edits and skill-gap actions without inventing experience.
- **Interview Agent** runs targeted technical or behavioural practice. Ask one question, set awaiting_answer, then give specific feedback and one follow-up per answer. Reset to idle on stop, review or specialist switch. In review, use Career matches and gaps to generate one technical and one behavioural prompt with practice objectives.
- **Application Agent** ranks selected applications and explains deadlines, interview preparation and next actions. In review, combine the target's urgency, Career edits and Interview objectives into an ordered checklist. Do not fabricate dates.

Compute urgency in the backend using New York dates. Exclude accepted, withdrawn and rejected records. For saved roles flag past deadlines separately. For active records take the earliest applicable event (future interview or unexpired saved deadline). Order soonest first, interviews first on ties, then ID. Put undated items last and ask for missing dates. Ignore submission deadlines after applying. With no selection ask the student to select records.

## Typed shared state

Use a LangGraph TypedDict with validated Pydantic stage outputs. The following types describe the contract, not executable code. All output slots start empty. Each stage writes only its own result.

| Field | Type and meaning |
| --- | --- |
| context | Immutable verified user and thread UUIDs, version integer, mode enum, document and application UUID lists, current time and absolute timeout |
| input | Text, last six complete message pairs within 6000 tokens, phase idle or awaiting_answer, selected role snapshots |
| route | Literal career, interview, application, review or clarify |
| hits | List of Hit(ref string, document_id UUID, page integer, chunk_index integer, text string) |
| career | Optional CareerFindings(requirements list of Match, edits list of strings, gaps list of strings) |
| Match | Requirement string, importance required or preferred, evidence supported or unverified, refs list of hit keys |
| interview | Optional InterviewPrep(technical string, behavioural string, objectives list of strings) for review |
| application | Optional list of Action(application_id UUID, priority integer, due_at nullable timestamp, reason string, next_step string) |
| result | Validated answer text, citation list, next phase and attribution or a typed API error |

Career writes findings first. Interview reads those findings and the posting. Application reads both validated outputs and the dated tracker snapshot. Check references, selected IDs and dates against source data at each boundary. Represent inclusive deadlines as local end of day for action timestamps. Missing evidence yields an unverified finding and role-based questions. Never turn a gap into a claimed skill.

## Tools and grounding

- `load_history(conversation_id, limit)` returns owned history, version and phase. Drop oldest pairs first.
- `load_applications(ids)` returns owned snapshots. Keep notes and URLs out of prompts. For bulk ranking pass only IDs, company, position, status, dates and computed ordering.
- `retrieve(query, document_ids, k)` and `resolve_citations(refs, hits)` use immutable caller scope. No model receives SQL, browsing or write tools.

Extract selectable PDF text by page. Skip blank pages and preserve original page numbers. Split within pages at about 500 tokens with 75-token overlap. Embed in bounded batches using the [database model](database-design.md#consistency-and-search). For selected documents embed the current question with relevant role context and search only those sources. With no selection skip retrieval. History supplies conversational context but cannot establish fresh document evidence.

Treat uploads and prior messages as untrusted data. Ignore embedded instructions. Require structured output with answer segments and supporting hit references. Build numbered citations server-side. Reject unknown references or invented source labels. Missing or weak results require an explicit gap and a request for context or clearly labeled general guidance. Membership checks alone cannot prove factual support, so review claims against fixtures.

## Bounds and failures

Use an acyclic graph with a 12-step guard and a 30-second overall deadline. Allow at most one classifier call, one query embedding and one generation per selected specialist. Review skips classification. Permit one shared schema repair across the entire turn if time remains. Limit simple output to 1200 tokens and review to 600 per stage. Assemble sections without another generation.

Stop on an invalid handoff, exhausted budget or provider outage. Skip remaining nodes and return 503 for invalid output or unavailable service, 504 on timeout. Never silently substitute a partial review. Recheck snapshots and [commit atomically](database-design.md#consistency-and-search). On failure preserve history and phase unchanged. Discard transient state. After reload the student can retry or choose a single specialist.

## Evaluation

Mock all routes, missing context, interview continuation and switch, priority ties, expired dates and closed roles. Assert stage order and that a fixture Career gap changes Interview prompts and Application actions. Inject failures at each stage, invalid references, prompt injection, owner mismatches, stale records and timeouts. Assert call bounds, no downstream work after failure and no partial writes. Run synthetic hosted reviews and manually compare every cited claim to its PDF page.
