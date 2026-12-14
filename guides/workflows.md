## Workflow code format

There is one public Workflow model and one public Run model: every workflow is
an exported `defineWorkflow(({ defineBoundary, defineBatch }) => ({ steps:
[...] }))` value from `@catamorphic/workflow`, and every run executes a
deployed commit.

### Boundaries and steps

A boundary is one atomic retry scope: if its callback fails, all operations in
that callback retry together. Orchestration code lives in boundary `run`
bodies; IO and business operations live in `"use step"` functions: plain
async functions with the exact `"use step"` directive, called from boundary
bodies. All functions take one destructured object parameter and carry JSDoc
display metadata.

```typescript
import { type BoundaryContext, defineWorkflow } from "@catamorphic/workflow";

/**
 * @displayname Welcome New User
 * @description Onboard a new user
 */
export const welcomeUser = defineWorkflow(({ defineBoundary }) => ({
  steps: [
    defineBoundary({
      run: async ({
        input,
      }: BoundaryContext<{ email: string; name: string }>) => {
        const user = await createUser({ email: input.email, name: input.name });
        await sendWelcomeEmail({ to: user.email, name: user.name });

        if (user.plan === "premium") {
          await assignPremiumBenefits({ userId: user.id });
        }

        await sendFollowUpEmail({ to: user.email });

        return { status: "complete", userId: user.id };
      },
    }),
  ],
}));
```

### Batch scopes

A batch scope is paged per-item processing with an optional sink. `defineBatchStep` is a
physical coalescing primitive for compatible calls inside `defineBatch.process`;
it does not define a Workflow or a separate logical step scope.

```typescript
import { defineWorkflow } from "@catamorphic/workflow";

export const processAccount = defineWorkflow(
  ({ defineBoundary, defineBatch }) => ({
    steps: [
      defineBoundary<{ accountId: string }, { accountId: string }>({
        retry: { maxAttempts: 3 },
        run: async ({ input }) => prepareAccount({ accountId: input.accountId }),
      }),
      defineBatch({
        source: async ({ input }: { input: { accountId: string } }) => ({
          source: recordsSource,
          config: { accountId: input.accountId },
        }),
        process: async ({ item }: { item: AccountRecord }) =>
          processRecord({ record: item }),
        sink: resultSink,
      }),
    ],
  }),
);
```

The parser and UI expose capabilities such as batch processing and
cancellation. There is no public stage concept, category switch, or separate
Run family for these capabilities. A workflow with no pause, retry backoff,
rate limit, batch, or child call settles inline when triggered synchronously:
inline request-response is a property of execution, not a separate authoring
form.

### Triggers

Workflows subscribe to trigger kinds in code (`triggers:
[trigger("kind", config)]`). Hosts define their own kinds with
`defineTriggerKind` (typed payloads and configs via zod, generated
`work-triggers.d.ts` per project) and fire them sync or async; a kind
whose payload varies per workflow uses typed holes, and kinds declared via
`mcpToolKinds` are served as MCP tools from `POST /projects/:id/mcp`, beside
the chat tools `POST /mcp` serves for every project.
Projects define their own kinds on top of the host's in `.work/triggers/`
(`defineTrigger({ name, from: trigger("webhook", { ... }), where })`), and
every binding may add a `where` filter the host checks before a run starts,
so a GitHub or Slack integration is project code on the webhook kind, whose
verification schemes and handshakes are declared in its config. The
`slack-threads` pack is the worked example, which an agent installs into a
project and adapts: a chat per Slack thread, replies posted back through a
gateway connection whose named operations are its capabilities.
The `pull-request-reviews` pack is the larger one: a code and
security review of every pull request that is not a draft, in a chat per
pull request on a dedicated review pool, verified by running the change and
reported to a workflow outside the sandbox. Its check shows the review in
progress from the moment it is queued, and verified findings post while the
review runs, a turn's first 30 on lines the diff shows.
It queues per pull request, so overlapping turns, progress and findings
publish commit-bound reviews, check runs and replies one at a time,
records each commit's verdict on the review chat, stamps every write that
creates something so a retry finds it, and leaves mutable PR descriptions,
dismissals and thread resolution to people.
A server no sender can reach polls instead: a workflow with `events:write`
records events of the project's own kinds
(`host["catamorphic.events"].record`), checked against each kind's filters,
deduplicated by id and dispatched like deliveries; the `github-polling` pack
feeds the GitHub kinds this way, so the review pack runs on a private server.

### Long-lived journeys: correlation keys, signals, shared rate budgets

A run may carry a **correlation key**: a host-meaningful identity for its
subject (a contact, an account, a subscription). It is unique among live runs of
the same workflow, which makes it at once an enrollment idempotency key and the
address external events use to reach the run. A boundary declares the shared
third-party budgets it draws on; buckets are keyed per tenant, so every workflow
naming the same `globalKey` draws on one budget.

```typescript
export const nurtureContact = defineWorkflow(({ defineBoundary }) => ({
  controls: { cancel: true },
  steps: [
    defineBoundary({
      rateLimits: [
        { globalKey: "email", capacity: 500, refillRatePerSecond: 100 },
      ],
      run: async ({ input, pause }: BoundaryContext<{ contactId: string }>) => {
        await sendWelcomeEmail({ contactId: input.contactId });
        return pause<{ clicked: boolean }, { contactId: string }>({
          signal: "reply",
          timeout: "72h",
          state: { contactId: input.contactId },
        });
      },
    }),
    defineBoundary({
      // A different step, a different provider, a different budget.
      rateLimits: [
        { globalKey: "whatsapp", partitionKey: "sender-1", capacity: 80, refillRatePerSecond: 20 },
      ],
      run: async ({ input }) => sendWhatsApp({ contactId: input.state.contactId }),
    }),
  ],
}));
```
