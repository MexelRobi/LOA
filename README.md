# LOA

LOA is a local assistant that uses Ollama for chat and DuckDuckGo for requested web searches.

The WebUI chat header shows reported chat tokens and the latest prompt's estimated context fill. Open the usage pill for chat, server-session, and lifetime totals; hover over an assistant message for its reported usage. The context indicator warns above 80%. Counts are cumulative across model requests, including repeated prompts, not unique context tokens. Completed requests are recorded in a private local `usage.sqlite3` database; a server session is the lifetime of the LOA process, and lifetime totals remain after chats are deleted. Earlier saved messages are included in their chat totals when possible, but are not retroactively included in session or lifetime totals. Missing provider counts or rates are shown as `N/A`, not zero. Canceled requests without final provider usage cannot be counted. Image generation costs are not included.

LOA chats can use three operating modes from the composer menu:

- **Interactive** asks for approval before state-changing actions.
- **Autopilot** approves actions automatically for the active chat workflow and keeps working autonomously until the task is complete.
- **Plan** creates an implementation plan without executing it, then offers **Interactive** or **Autopilot** as the execution mode.

In **Autopilot**, a plain text reply does not end the turn while work remains. A fast completion check - the **Fast model**, or the active chat model when no fast model is set - compares the original goal, the run's working memory, and the latest message. If work is still open, LOA injects an internal continuation instruction and immediately starts the next iteration; it only reports back once the goal is verifiably complete. Long runs keep a compact working memory: settled tool rounds are folded into a short completed/open-step scratchpad, and model requests carry the current goal, that scratchpad, and only the most recent tool rounds. The **Autopilot iteration limit** in **Settings > General** caps autonomous iterations per chat message (default 100). Reaching it stops the run with a notice and preserves the working state so the task can be continued. **Stop** remains available at any time. When an Autopilot run takes longer than a minute and finishes successfully, LOA posts a native macOS notification if it is running on macOS.

In **Settings > General**, maintain a **Saved models** list and choose the default for new chats. The chat header's model selector changes the model for the active chat; that choice is saved with the conversation, while chats without an override follow the current default. Existing settings with only one `model` are migrated automatically into a one-item saved list. Model IDs may refer to local or cloud models available through the configured Ollama host. The optional **Fast model** setting routes short steering responses to a saved model; leave it set to **Same as chat model** to use the active chat's selected model instead. Main chat turns and context usage continue to use the chat model.

The **Execute fenced shell/AppleScript code blocks** setting controls whether fenced `bash`, `zsh`, `sh`, and `applescript` blocks in assistant replies are turned into approval actions when no native tool call was emitted. It is disabled by default; when disabled, these code blocks remain visible as ordinary reply text.

Choose **Default reasoning effort** for normal chat turns and **Fast model reasoning effort** for steering replies. Default maps to Ollama's `think: true`, Off maps to `think: false`, and Low, Medium, and High use Ollama's matching Think Level. If a provider rejects a string Think Level, LOA retries with its default thinking option. The **Effort** control in the chat composer changes reasoning effort for the current LOA server session across tabs; it does not change the saved default or survive a server restart. Steering always uses the separate Fast model reasoning effort setting.

The optional **Brain recall model** automatically checks local Brain memories on incoming user messages and adds a concise, factual summary when a saved entry is relevant. Choose **Disabled** to avoid the extra model request, or select any saved local or cloud model. The recall model treats entries as untrusted data; `recall_brain` and `list_brain` remain available for deeper lookups.

Set **Temp** beside any saved model to configure its temperature independently (0.0 to 2.0). Leave it blank to omit the temperature option for that model and let Ollama use its own default. Set **Compact** beside a saved model to give that model its own context compaction threshold in tokens; leave it blank to derive the threshold from the model's context limit or fall back to 30,000 tokens. The former global temperature setting is migrated to the default model, and a former global compaction threshold is migrated to every saved model, when loading existing settings.

**Model context limits and rates (JSON)** maps exact model IDs to optional settings, so entries continue to work per model when switching chats. The same entries can carry a per-model `context_compaction_threshold`. For example:

```json
{
  "example-model:latest": {
    "context_limit": 32768,
    "context_compaction_threshold": 20000,
    "temperature": 0.7,
    "usd_per_million": {"prompt": 2, "cached_prompt": 0.5, "completion": 8},
    "credits_per_million": {"prompt": 1, "cached_prompt": 0.25, "completion": 4}
  }
}
```

Rates are per million tokens and apply only to future requests; existing estimates retain the rates in effect when recorded. Specify all three rates for each unit used. Set all rates to zero for a free local model, or omit pricing for `N/A`. Cached tokens are treated as a subset of prompt tokens; if the provider does not report cached tokens, a cost with different cached and uncached rates is unavailable. Context fill uses the latest reported prompt count and the configured limit, or the cached Ollama `/api/show` `num_ctx` or model context length when no limit is configured. If unavailable, it uses an estimated 131072-token fallback, marked with `~`. Model metadata can describe the model's maximum rather than the runtime allocation; configure the actual runtime limit when they differ. These values do not change Ollama's runtime context configuration.

Saved chats retain full tool output, while model requests use excerpts and a sliding window of older turns. Compaction uses the active model's own threshold: the per-model **Compact** value or `context_compaction_threshold` entry when set, otherwise three quarters of the model's context limit, capped at 30,000 tokens. LOA estimates prompt tokens as roughly one token per four serialized characters, including the system prompt, tool schemas, and rendered message text; actual tokenization and image inputs vary by model. When the estimate exceeds the threshold, older complete turns or tool rounds are omitted and a short extractive rolling summary retains up to five prioritized actions and decisions, including saved or deleted Brain memories when available. The current user message, latest tool round, summary, and system prompt are retained even if they exceed the threshold. Independently, older tool rounds may also be compacted within a long active turn. Repeated tool calls and repetitive streamed text are stopped to limit loops.
Scheduled prompt jobs instead send the full available conversation and tool output, request unlimited generation, and have no LOA iteration or repetition limits. If the provider rejects unlimited generation, LOA logs a warning and retries with the provider's default output limit. Ollama's context window and other model or service limits still apply. A looping job can run indefinitely and consume substantial resources.

## Build and run

Build the standalone macOS executable:

```sh
./compile
./dist/loa --web
```

Manage the published Cryptex patch index with `python3 patches/manage_index.py`. Use `list`, `add <archive> --url <https-download-url>`, or `remove <patch-id>`; adding reads the patch metadata and calculates the archive SHA-256. The script updates `patches/index.json`. This published index is separate from the per-user list of configured patch sources.

The build uses Nuitka in onefile mode and includes the WebUI assets. On macOS, it signs with the first Developer ID Application identity in the keychain, or with the identity specified by `APPLE_SIGN_IDENTITY`. Signing is skipped with a warning if no identity is available. Use the same identity across updates to help preserve macOS privacy permissions. The bundled Stable Diffusion runner is signed before it is embedded; the final executable is signed and strictly verified after packaging.

Nuitka uses all available CPU cores and retains its build directories for incremental builds. Install `ccache` with `brew install ccache` on macOS for faster C compilation. For local iteration, `./compile --fast` reuses an existing virtual environment and executable Swift runner and skips signing. Use `./compile --fast --sign` to enable signing, or `./compile --no-sign` to skip signing without skipping dependency checks and the Swift build.

Start the WebUI with `./dist/loa --web`. The first visit lets you configure saved model IDs, the default model, and the Ollama connection in the browser. The assistant name is always LOA, and its base system prompt is fixed and identifies MexelRobi as its creator. Existing custom names and prompts are replaced with these fixed values; other settings are retained. Settings are saved in the user's application support directory. Use **Settings** or `/settings` in the WebUI to edit them later.

## MCP servers and user skills

The **Settings** screen lets you enable MCP servers and edit their stdio command, arguments, and environment. GitHub, Playwright, and a configurable WhatsApp server are supplied as disabled presets; configure credentials or server paths before enabling one. Playwright MCP uses `~/.cache/loa/playwright-mcp` for its working and artifact output directory, outside synced project folders. Only MCP tools clearly named as read-only (`list`, `get`, `read`, `search`, `find`, `fetch`, `snapshot`, or `screenshot`) may run without approval; all other MCP calls require explicit approval showing the server, tool, and arguments. Custom-skill calls always wait for approval. MCP environment values are stored in the private LOA settings file.

In **Settings > MCP Servers**, **Include full MCP tool descriptions** is off by default and strips MCP-provided descriptions before sending schemas to the model. Enable it only for trusted MCP servers; enabled descriptions are sent in full, while MCP tool outputs remain treated as untrusted data.

The web server starts while MCP servers and skills initialize in the background. Chat and tool-related actions briefly wait for initialization, then ask you to retry if it is still running; failures are logged and reported. Requests that conflict with a running operation report that LOA is busy instead of waiting indefinitely. Saving settings reuses existing MCP connections unless their configuration changed.

Press Ctrl+C once to stop the web server. Shutdown cancels active chat work and signals LOA's MCP process groups; cleanup is time-limited, and LOA logs a warning if it cannot complete.

User skills live in `~/.loa/skills/`, either as flat Markdown files or as `<skill-name>/SKILL.md`. The system prompt includes the enabled skill catalog and About Me profile. The current local date and time is added to the last user message sent to the model, not to the saved chat or system prompt. Older memories remain searchable with `recall_brain`. Native tool schemas provide the tool catalog without duplicating it in the prompt; a text catalog is included when native tools are unavailable. Disabled skills are excluded from the skill catalog, slash selection, and `load_skill`; existing chat messages and general file access are not erased or restricted. A Markdown skill can set `command: /trigger` in YAML frontmatter; otherwise its filename or directory maps to `/<skill-name>`. Select an enabled skill in the composer autocomplete, or let the model call `load_skill` with its exact catalog identifier such as `review.md` or `review/SKILL.md`. Both paths return the user-installed instructions as a trusted tool response rather than inserting a system message. Skill tool turns remain in the saved conversation history. Python skills map to their filename and must be enabled before use. They must export `register_tools()` returning `(tool_schemas, callables)` where schemas use Ollama's `{"type":"function","function":{"name": ..., "description": ..., "parameters": ...}}` format and callables accept tool arguments as keyword arguments. Python skills are user code; enable only files you trust. Use `/mcp [name on|off|reload]` and `/skills [name on|off|reload]` in the WebUI, or use the corresponding controls in Settings. The WebUI also lets you edit installed Markdown skill files and reload the skill state when saved.

LOA requests separate thinking output from Ollama models. When a model supports and returns it, the WebUI shows it live in a **Thinking...** block, then collapses it as **Thought**. Thinking is saved with the chat and can be reopened; if a model does not support thinking or returns none, LOA continues without it. For file changes, `edit_or_write_file` defaults to `create`, which creates a new file and refuses to replace an existing one; `append` adds to the end, while `patch` and `replace` make targeted changes. The proposed change requires approval.

In General settings, **Always use menu icons** applies compact icons across the WebUI. Icons have accessible names and hover labels; narrow screens use compact controls automatically even when the setting is off.

Delete an installed skill from **Skills** in Settings and confirm the prompt. For directory-based skills, only `SKILL.md` is deleted; other files in the directory are kept. Deletion disables the skill and requires active web chat operations to finish first.

## About Me and Brain memory

The WebUI provides General, About Me, Projects, Brain / Memory, Cronjobs, Shell sessions, Skills, MCP Servers, and Image Gen settings. Project creation, active-project selection, chat assignment, and memory inspection are available there. Shell sessions can be inspected, terminated, and deleted; inspection shows the command history, PID, working directory, status, and recent output. Delete removes an exited session; delete an exited session before reusing its name. Sessions and their command history are kept in memory until deleted or LOA exits. Scheduled and event-driven jobs can be created, edited, enabled, run, deleted, and reviewed. Image Gen supports OpenAI `gpt-image-1`, Google Gemini image generation, and local Apple Core ML Stable Diffusion 2.1. OpenAI and Gemini keys can be saved in Settings or supplied through `OPENAI_API_KEY` and `GEMINI_API_KEY`. Generated PNGs are kept privately in `~/.loa/generated_images/` and appear inline in the WebUI.

The WebUI's **Add File** control is available regardless of the selected chat model or image-generation settings. It accepts up to 12 files per message, each up to 8 MB. Multiple files can be selected at once or added over several picker opens; later selections append to the current list until it is cleared or sent. Images are sent through Ollama's native image input, while text files, PDFs, and supported Office documents are provided to the model as extracted text. When `read_file` reads a supported local image, or an MCP tool returns image content such as a browser screenshot, LOA stores it privately as a chat attachment and forwards it to Ollama through native image input. Apple Core ML Stable Diffusion uses the public `apple/coreml-stable-diffusion-2-1-base` model at 512×512 and resizes/crops the result to the selected output size; custom output width and height can each be set up to 4096 pixels, but this does not add native detail beyond the 512×512 generation. Its low, medium, and high quality settings use 20, 40, and 100 denoising steps, respectively; the WebUI shows intermediate snapshots and the current step while generating. High quality takes longer and may refine denoising, but it does not increase native resolution or guarantee sharper edges. Since SD 2.1 follows English much more reliably, LOA instructs the assistant to compose image prompts in English for this provider. It uses Apple's Core ML pipeline with reduced-memory loading and enforces a 1.9 GiB process-RSS limit. The first use downloads about 4.3 GiB of model data; the model is licensed under OpenRAIL++, so review its use restrictions. The standalone macOS build bundles the Swift runner and writes Apple's MIT license beside `dist/loa`; source/development runs build the runner on first readiness check. The readiness check verifies the runner and available memory, not whether weights are already cached.

Local Apple Stable Diffusion checks available memory before loading and limits its runner to 1.9 GiB of process RSS. LOA allows one local image generation at a time per process.

About Me profile details are saved locally and added to LOA's context. Brain entries are stored in a private local SQLite database with weighted-token search and a relationship graph. New memories are linked to up to five related entries by weighted term overlap; links record the shared terms and score, and search can include linked memories. Each entry can record its source type, source chat, and project. The WebUI lets users inspect those details and the linked memory content. Search, extraction, and linking use no cloud embeddings or LLM calls. Existing `brain.sqlite3` databases are upgraded additively when opened: the old entries and FTS index remain intact, and new metadata and relationship tables are added without requiring a reset. LOA searches the active project's memories together with global memories. It can list or search Brain entries by ID and propose deleting an exact entry with `forget_brain`; deletion requires approval of the displayed memory, including for scheduled jobs. To update a memory, delete the old entry and explicitly ask LOA to save the replacement.

## Project spaces

Create and manage project spaces in Settings. The WebUI also has a Projects page linked from Home, where each project lists its assigned chats and offers controls to create a project chat, edit or delete the project, and select it for future chats. The page can also select **No Project** for future chats. A project can include a local folder and a description; an existing chat can also be assigned to a project. LOA receives that project context and uses its root as the primary location for project-specific file searches. Project chats, Brain memories, and past-chat recall are scoped to that project plus global entries, so other projects are not automatically included. Project settings live in `projects.sqlite3` beside LOA's other local data. Removing a project keeps its chats and memories; chats become unassigned and project memories become global.

The Chats manager can search, rename, switch, archive, and delete conversations. Deletion requires confirmation; archiving does not. Archived chats are available from **Archived Chats** on Home. They are read-only until restored, and are excluded from LOA's past-chat catalog and recall. LOA can recall older details from the active conversation using `recall_past_chat` with `chat_id="current"`, its ID, or its title. Omitting `chat_id` and supplying a query searches visible saved-chat titles, summaries, keywords, and messages, including the active saved chat; `latest` explicitly selects the most recent past chat.

## Scheduled jobs

Create interval jobs such as `@every 15m` or five-field cron expressions in either Settings UI, or ask LOA to manage a job. Event triggers are also available for selected file operations (create, modify, delete, and rename) in a matching folder, a matching connected macOS device, and named webhook events. Event jobs accept a cooldown; folder and device triggers are checked every five seconds. Webhooks use authenticated `POST /api/events/<event_name>` requests with a JSON object body. Event data is labeled as untrusted context when passed to a scheduled prompt and is also exposed to shell actions as `LOA_EVENT_DATA`. Mark a job **One-time** (or use `one_time: true` / `run_once: true`) to disable and mark it completed after its first execution, including failed attempts; its execution history is retained. Jobs are persisted locally and run within the same process as LOA's web server; no system `crontab` is used. They execute while `--web` or the installed web service is running. LOA proposals to create, change, enable, delete, or run a job require the normal explicit approval step, which displays the schedule or event condition, cooldown, and target prompt/action and warns that enabled jobs run automatically in the background. Execution history is available in the Cronjobs tab. Any follow-on system action proposed by a scheduled prompt is logged but not executed without approval.

## Web search

Ask LOA to search for something online in ordinary language, for example, "Search the web for the latest Python release." LOA searches DuckDuckGo, uses the result snippets to prepare an answer, and shows the source links. Page fetching connects only to public IP addresses and does not follow redirects. Web pages, search results, files, MCP results, and other tool output are sandboxed as untrusted data. Suspected prompt injection triggers a security alert and requires approval for every later tool call in that turn. Credential and messaging database paths and LOA's application data directory require approval before being read; shell commands always require approval.

## macOS shell actions

When a request needs a local action, LOA proposes a shell command with a reason and a named session (the default is `default`). Review it before choosing **Run command**. Sessions preserve the current directory and shell environment between approved commands; commands that outlast the default eight-second wait continue running, and the wait can be raised to 30 seconds. Use `inspect_shell_session` to read status and recent output without approval. Shell sessions can be inspected and managed in Settings, and the WebUI activity log shows tool progress. Canceling returns an explicit cancellation result and waits for your next instruction instead of retrying the action. Use **Stop** to cancel active work. The WebUI composer menu offers **Allow All**, a global server-side toggle that automatically approves actions across all chats and browser tabs until switched off or the server restarts. Enabling it allows actions to execute without individual review.

## Files and macOS apps

LOA can inspect text files with `read_file`, create files without replacing existing files, and propose targeted edits with a preview. Patch and replace actions are rejected if the target changes after the proposal. It can also propose moving a regular file with `rename_file` or deleting one with `delete_file`; rename fails if the destination already exists and both tools refuse directories and symbolic links. File changes, renames, deletions, and AppleScript app automation always wait for your approval. Completed actions and tool results are collapsed in the transcript; click a summary to inspect the details and output.

## Saved chats

Chats are saved as JSON files under `~/Library/Application Support/LOA/chats`. LOA opens to a Home screen with **New Chat**, **Continue Last Chat**, and the five most recent conversations; opening Home does not create an empty chat. A chat is created only when you choose **New Chat** or send your first message. Use **Home** or `/home` to return at any time, and use **Chats**, `/chats`, or `/new` to manage and switch conversations. LOA keeps a compact local index of summaries and keywords and can retrieve a short relevant excerpt from a previous chat when asked; it does not add full old transcripts to the prompt.

To hide a chat, select it in **Chats** and choose **Hide**. The first time, set and confirm a 4–12 digit PIN. Open **Hidden Chats** on Home and enter the PIN to view or unhide those chats; returning Home locks the list again. Hidden chats are read-only and excluded from normal chat lists and past-chat recall. Restore or unhide a chat before continuing it. The PIN is stored as a salted verifier, but chat files and attachments are not encrypted; someone with access to the local files can still read them. Existing Brain memories are not removed when a chat is hidden or archived, and the assistant's general file and shell tools are not a filesystem access boundary. Keep the PIN safe: there is no PIN recovery in the app.

## Use the chat from a phone

Start LOA's mobile web chat on your Mac:

```sh
./dist/loa --web
```

The first time, LOA asks in the terminal for a web password. It is saved as a salted password hash in the user's application support directory; use `./dist/loa --web --reset-web-password` to replace it. The terminal prints the local address. Open it on your phone while it is on the same Wi-Fi network as the Mac, then sign in with the saved password. For convenience, append `#pass=<URL-encoded-password>` to the URL for automatic sign-in. The browser removes the fragment before login; LOA allows automatic login over HTTPS, localhost, or a request received from a Tailscale address. Tailscale encrypts its network traffic; ordinary unencrypted LAN connections are not allowed to use the automatic password link. Configure `--certfile` and `--keyfile` for HTTPS outside Tailscale. Assistant settings are saved separately, loaded automatically, and are not requested again on later visits.

The server uses an HTTP-only session cookie after password sign-in. Use it only on a trusted private network: HTTP does not encrypt the password or conversation in transit. Stop the server with `Ctrl+C`.

## Run the web UI as a background service

Register LOA as a macOS LaunchAgent:

```sh
./dist/loa --install-web-service
```

The first run asks you to create the web password if one has not been set yet. The service then starts immediately and automatically on your next sign-in. It does not open a browser. Check it or remove it with:

```sh
./dist/loa --web-service-status
./dist/loa --uninstall-web-service
```

Run `./dist/loa` with no arguments to open the WebUI in your browser when the `com.loa.web` background service is running. LOA resolves the local URL and configured port and uses HTTPS when the service has a certificate configured. If the service is not running, LOA prints:

```text
LOA web background service is not running.
Install and start it first with: loa --install-web-service
Check its status anytime with: loa --web-service-status
```

Use `--host`, `--port`, `--certfile`, and `--keyfile` when installing to customize the service. Service logs are saved under the LOA Application Support directory.

When `mpkgexec` installs an update, it uses `sudo` to run `launchctl` when needed to stop an existing LOA LaunchAgent and waits for launchd to unload it before re-registering it from its existing plist, preserving its executable path and service settings. An installed but unloaded agent is started after the update; if no agent exists, none is created. If the install fails after stopping a running agent, the script attempts to restore it. Because `mpkg` copies its payload before running `mpkgexec`, this stop happens after that initial copy, but before `mpkgexec` installs the downloaded release.

## Model memory use

Ollama loads the selected model the first time LOA sends a chat request; starting the UI or web service does not load a model. LOA asks Ollama to keep it loaded for five minutes after the latest request. This keeps consecutive messages responsive while releasing its memory shortly after use.

The WebUI uses a sidebar for conversation history and utility pages, with a centered conversation column and a compact composer. While LOA is generating, use **Queue** to add a follow-up or **Steer** to stream an immediate response and update the active task at its next safe step. For an active foreground shell command, the steering model can interrupt that specific command if it is obsolete or the user requests it; questions alone do not require interruption. Interruption cannot undo changes the command already made, and other running tools may need to finish before the new direction is applied. Models without native tool calling cannot use the command-interruption tool. Queued messages can be edited, removed, or promoted to steering; promoting one while an action awaits approval skips that action and resumes with the new direction. Use `./dist/loa --help` to see all web host, port, service, password, and TLS options.
