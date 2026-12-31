"use strict";

let fragmentPassword = null;
const fragmentParams = new URLSearchParams(window.location.hash.slice(1));
if (fragmentParams.has("pass")) {
  fragmentPassword = fragmentParams.get("pass") || null;
  history.replaceState(
    history.state,
    "",
    `${window.location.pathname}${window.location.search}`,
  );
}

const elements = {
  appTitle: document.querySelector("#app-title"),
  workspaceSidebar: document.querySelector("#workspace-sidebar"),
  sidebarSearchToggle: document.querySelector("#sidebar-search-toggle"),
  sidebarCollapse: document.querySelector("#sidebar-collapse"),
  homeChatSearch: document.querySelector("#home-chat-search"),
  homePanel: document.querySelector("#home-panel"),
  homeComposer: document.querySelector("#home-composer"),
  homeNewChat: document.querySelector("#home-new-chat"),
  sidebarNewProject: document.querySelector("#sidebar-new-project"),
  homeProjectList: document.querySelector("#home-project-list"),
  sidebarHiddenBanner: document.querySelector("#sidebar-hidden-banner"),
  sidebarHiddenLock: document.querySelector("#sidebar-hidden-lock"),
  sidebarHiddenChats: document.querySelector("#sidebar-hidden-chats"),
  sidebarArchivedChats: document.querySelector("#sidebar-archived-chats"),
  homeProfileName: document.querySelector("#home-profile-name"),
  homeProfileModel: document.querySelector("#home-profile-model"),
  homeExploreProject: document.querySelector("#home-explore-project"),
  homeShellSessions: document.querySelector("#home-shell-sessions"),
  homeScheduledJobs: document.querySelector("#home-scheduled-jobs"),
  homeHiddenChats: document.querySelector("#home-hidden-chats"),
  homeArchivedChats: document.querySelector("#home-archived-chats"),
  homeSettings: document.querySelector("#home-settings"),
  homeLogout: document.querySelector("#home-logout"),
  homeRecentChats: document.querySelector("#home-recent-chats"),
  homeStatus: document.querySelector("#home-status"),
  projectsPanel: document.querySelector("#projects-panel"),
  projectWorkspaceTitle: document.querySelector("#project-workspace-title"),
  projectWorkspaceDescription: document.querySelector("#project-workspace-description"),
  projectWorkspaceDirectory: document.querySelector("#project-workspace-directory"),
  projectWorkspaceEdit: document.querySelector("#project-workspace-edit"),
  projectWorkspaceDelete: document.querySelector("#project-workspace-delete"),
  projectComposer: document.querySelector("#project-composer"),
  projectChatList: document.querySelector("#project-chat-list"),
  projectWorkspaceStatus: document.querySelector("#project-workspace-status"),
  projectDialog: document.querySelector("#project-dialog"),
  projectDialogForm: document.querySelector("#project-dialog-form"),
  projectDialogHeading: document.querySelector("#project-dialog-heading"),
  projectDialogName: document.querySelector("#project-dialog-name"),
  projectDialogDirectory: document.querySelector("#project-dialog-directory"),
  projectDialogDescription: document.querySelector("#project-dialog-description"),
  projectDialogStatus: document.querySelector("#project-dialog-status"),
  projectDialogSave: document.querySelector("#project-dialog-save"),
  projectDialogClose: document.querySelector("#project-dialog-close"),
  projectDialogCancel: document.querySelector("#project-dialog-cancel"),
  archivedChatsDialog: document.querySelector("#archived-chats-dialog"),
  archivedChatsClose: document.querySelector("#archived-chats-close"),
  archivedChatsSearch: document.querySelector("#archived-chats-search"),
  archivedChatsList: document.querySelector("#archived-chats-list"),
  archivedChatsStatus: document.querySelector("#archived-chats-status"),
  chatPanel: document.querySelector("#chat-panel"),
  activeChatTitle: document.querySelector("#active-chat-title"),
  modelPill: document.querySelector("#model-pill"),
  modelMenu: document.querySelector("#model-menu"),
  chatActionsToggle: document.querySelector("#chat-actions-toggle"),
  chatActionsMenu: document.querySelector("#chat-actions-menu"),
  hideActiveChat: document.querySelector("#hide-active-chat"),
  archiveActiveChat: document.querySelector("#archive-active-chat"),
  exportChat: document.querySelector("#export-chat"),
  deleteActiveChat: document.querySelector("#delete-active-chat"),
  chatUsage: document.querySelector("#chat-usage"),
  usageBreakdown: document.querySelector("#usage-breakdown"),
  compactConversation: document.querySelector("#compact-conversation"),
  composerMenuToggle: document.querySelector("#composer-menu-toggle"),
  composerMenu: document.querySelector("#composer-menu"),
  allowAllButton: document.querySelector("#allow-all-button"),
  reasoningEffortButton: document.querySelector("#reasoning-effort-button"),
  reasoningEffortOptions: document.querySelector("#reasoning-effort-options"),
  allowAllIndicator: document.querySelector("#allow-all-indicator"),
  messages: document.querySelector("#messages"),
  chatForm: document.querySelector("#chat-form"),
  messageInput: document.querySelector("#message-input"),
  chatFiles: document.querySelector("#chat-files"),
  attachmentList: document.querySelector("#attachment-list"),
  addFileButton: document.querySelector("#add-file-button"),
  chatFileNames: document.querySelector("#chat-file-names"),
  clearChatFiles: document.querySelector("#clear-chat-files"),
  skillAutocomplete: document.querySelector("#skill-autocomplete"),
  selectedSkillChips: document.querySelector("#selected-skill-chips"),
  sendButton: document.querySelector("#send-button"),
  steerButton: document.querySelector("#steer-button"),
  breakLoopButton: document.querySelector("#break-loop-button"),
  queueBar: document.querySelector("#queue-bar"),
  pausedControls: document.querySelector("#paused-controls"),
  resumeChat: document.querySelector("#resume-chat"),
  homeToggle: document.querySelector("#home-toggle"),
  connectionStatus: document.querySelector("#connection-status"),
  settingsToggle: document.querySelector("#settings-toggle"),
  chatsToggle: document.querySelector("#chats-toggle"),
  logoutButton: document.querySelector("#logout-button"),
  settingsClose: document.querySelector("#settings-close"),
  settingsPanel: document.querySelector("#settings-panel"),
  saveSettings: document.querySelector("#save-settings"),
  chatsPanel: document.querySelector("#chats-panel"),
  chatsHeading: document.querySelector("#chats-heading"),
  chatsClose: document.querySelector("#chats-close"),
  savedChats: document.querySelector("#saved-chats"),
  chatTitle: document.querySelector("#chat-title"),
  chatSearch: document.querySelector("#chat-search"),
  chatsStatus: document.querySelector("#chats-status"),
  chatOpen: document.querySelector("#chat-open"),
  chatNew: document.querySelector("#chat-new"),
  chatRename: document.querySelector("#chat-rename"),
  chatHide: document.querySelector("#chat-hide"),
  hiddenPinDialog: document.querySelector("#hidden-pin-dialog"),
  hiddenPinForm: document.querySelector("#hidden-pin-form"),
  hiddenPinHeading: document.querySelector("#hidden-pin-heading"),
  hiddenPin: document.querySelector("#hidden-pin"),
  hiddenPinConfirm: document.querySelector("#hidden-pin-confirm"),
  hiddenPinConfirmGroup: document.querySelector("#hidden-pin-confirm-group"),
  hiddenPinStatus: document.querySelector("#hidden-pin-status"),
  hiddenPinCancel: document.querySelector("#hidden-pin-cancel"),
  chatDelete: document.querySelector("#chat-delete"),
  chatArchive: document.querySelector("#chat-archive"),
  settingsHeading: document.querySelector("#settings-heading"),
  settingsForm: document.querySelector("#settings-form"),
  settingsStatus: document.querySelector("#settings-status"),
  savedModelsList: document.querySelector("#saved-models-list"),
  savedModelId: document.querySelector("#saved-model-id"),
  addSavedModel: document.querySelector("#add-saved-model"),
  fastModel: document.querySelector("#fast-model"),
  reasoningEffort: document.querySelector("#reasoning-effort"),
  fastReasoningEffort: document.querySelector("#fast-reasoning-effort"),
  brainModel: document.querySelector("#brain-model"),
  ollamaHost: document.querySelector("#ollama-host"),
  modelUsage: document.querySelector("#model-usage"),
  mcpLazyLoading: document.querySelector("#mcp-lazy-loading"),
  mcpIncludeDescriptions: document.querySelector("#mcp-include-descriptions"),
  menuIcons: document.querySelector("#menu-icons"),
  fencedCodeCommands: document.getElementById("fenced-code-commands"),
  maxAutopilotTurns: document.getElementById("max-autopilot-turns"),
  imageGenEnabled: document.querySelector("#image-gen-enabled"),
  imageGenProvider: document.querySelector("#image-gen-provider"),
  imageGenModel: document.querySelector("#image-gen-model"),
  imageGenApiKey: document.querySelector("#image-gen-api-key"),
  imageGenKeyStatus: document.querySelector("#image-gen-key-status"),
  imageGenClearKey: document.querySelector("#image-gen-clear-key"),
  imageGenSize: document.querySelector("#image-gen-size"),
  imageGenQuality: document.querySelector("#image-gen-quality"),
  imageGenCheck: document.querySelector("#image-gen-check"),
  imageGenStatus: document.querySelector("#image-gen-status"),
  imageLightbox: document.querySelector("#image-lightbox"),
  imageLightboxImage: document.querySelector("#image-lightbox-image"),
  imageLightboxClose: document.querySelector("#image-lightbox-close"),
  patchBanner: document.querySelector("#patch-banner"),
  patchBannerTitle: document.querySelector("#patch-banner-title"),
  patchBannerDetail: document.querySelector("#patch-banner-detail"),
  patchBannerMeta: document.querySelector("#patch-banner-meta"),
  patchState: document.querySelector("#patch-state"),
  patchActiveId: document.querySelector("#patch-active-id"),
  patchOverlay: document.querySelector("#patch-overlay"),
  patchBinarySha: document.querySelector("#patch-binary-sha"),
  patchRestartHint: document.querySelector("#patch-restart-hint"),
  patchRestartService: document.querySelector("#patch-restart-service"),
  patchInstalledList: document.querySelector("#patch-installed-list"),
  patchAvailableList: document.querySelector("#patch-available-list"),
  patchSourceList: document.querySelector("#patch-source-list"),
  patchSourceType: document.querySelector("#patch-source-type"),
  patchSourceLocation: document.querySelector("#patch-source-location"),
  patchAddSource: document.querySelector("#patch-add-source"),
  patchRefresh: document.querySelector("#patch-refresh"),
  patchStatus: document.querySelector("#patch-status"),
  mcpServers: document.querySelector("#mcp-servers"),
  mcpControls: document.querySelector("#mcp-controls"),
  refreshMcpControls: document.querySelector("#refresh-mcp-controls"),
  skillsList: document.querySelector("#skills-list"),
  skillEditor: document.querySelector("#skill-editor"),
  skillEditorName: document.querySelector("#skill-editor-name"),
  skillEditorDescription: document.querySelector("#skill-editor-description"),
  skillEditorContent: document.querySelector("#skill-editor-content"),
  saveSkillEdit: document.querySelector("#save-skill-edit"),
  cancelSkillEdit: document.querySelector("#cancel-skill-edit"),
  skillsStatus: document.querySelector("#skills-status"),
  newSkillName: document.querySelector("#new-skill-name"),
  newSkillContent: document.querySelector("#new-skill-content"),
  createSkill: document.querySelector("#create-skill"),
  reloadSkills: document.querySelector("#reload-skills"),
  resetHost: document.querySelector("#reset-host"),
  settingsTabs: document.querySelector(".settings-tabs"),
  profileName: document.querySelector("#about-name"),
  profilePreferences: document.querySelector("#about-preferences"),
  profileHardware: document.querySelector("#about-hardware"),
  profileRoutines: document.querySelector("#about-routines"),
  profileGoals: document.querySelector("#about-goals"),
  profileNotes: document.querySelector("#about-notes"),
  saveProfile: document.querySelector("#save-profile"),
  profileStatus: document.querySelector("#profile-status"),
  projectSelection: document.querySelector("#project-selection"),
  projectAssignChat: document.querySelector("#project-assign-chat"),
  projectUpdate: document.querySelector("#project-update"),
  projectDelete: document.querySelector("#project-delete"),
  projectName: document.querySelector("#project-name"),
  projectDirectory: document.querySelector("#project-directory"),
  projectDescription: document.querySelector("#project-description"),
  projectCreate: document.querySelector("#project-create"),
  projectStatus: document.querySelector("#project-status"),
  brainSearch: document.querySelector("#brain-search"),
  brainProjectFilter: document.querySelector("#brain-project-filter"),
  brainEntries: document.querySelector("#brain-entries"),
  brainContent: document.querySelector("#brain-content"),
  brainCategory: document.querySelector("#brain-category"),
  brainAddProject: document.querySelector("#brain-add-project"),
  brainAdd: document.querySelector("#brain-add"),
  brainStatus: document.querySelector("#brain-status"),
  brainEntryDialog: document.querySelector("#brain-entry-dialog"),
  brainEntryContent: document.querySelector("#brain-entry-content"),
  brainEntryCategory: document.querySelector("#brain-entry-category"),
  brainEntryProject: document.querySelector("#brain-entry-project"),
  brainEntryId: document.querySelector("#brain-entry-id"),
  brainEntryCreated: document.querySelector("#brain-entry-created"),
  brainEntrySourceLabel: document.querySelector("#brain-entry-source-label"),
  brainEntrySource: document.querySelector("#brain-entry-source"),
  brainEntrySourceType: document.querySelector("#brain-entry-source-type"),
  brainEntryChatLabel: document.querySelector("#brain-entry-chat-label"),
  brainEntryChatId: document.querySelector("#brain-entry-chat-id"),
  brainEntryMetadataLabel: document.querySelector("#brain-entry-metadata-label"),
  brainEntryMetadata: document.querySelector("#brain-entry-metadata"),
  brainEntryTokens: document.querySelector("#brain-entry-tokens"),
  brainEntryRelated: document.querySelector("#brain-entry-related"),
  brainEntryStatus: document.querySelector("#brain-entry-status"),
  brainEntrySave: document.querySelector("#brain-entry-save"),
  brainEntryDelete: document.querySelector("#brain-entry-delete"),
  brainEntryClose: document.querySelector("#brain-entry-close"),
  brainDialogClose: document.querySelector("#brain-dialog-close"),
  cronjobsList: document.querySelector("#cronjobs-list"),
  subagentsList: document.querySelector("#subagents-list"),
  subagentsEnabled: document.querySelector("#subagents-enabled"),
  subagentsEnabledStatus: document.querySelector("#subagents-enabled-status"),
  cronName: document.querySelector("#cron-name"),
  cronTriggerType: document.querySelector("#cron-trigger-type"),
  cronScheduleField: document.querySelector("#cron-schedule-field"),
  cronSchedule: document.querySelector("#cron-schedule"),
  cronTriggerConfig: document.querySelector("#cron-trigger-config"),
  cronFolderPath: document.querySelector("#cron-folder-path"),
  cronFolderPattern: document.querySelector("#cron-folder-pattern"),
  cronDeviceMatch: document.querySelector("#cron-device-match"),
  cronWebhookEvent: document.querySelector("#cron-webhook-event"),
  cronCooldown: document.querySelector("#cron-cooldown"),
  cronPayload: document.querySelector("#cron-payload"),
  cronActionType: document.querySelector("#cron-action-type"),
  cronAutoApprove: document.querySelector("#cron-auto-approve"),
  cronOneTime: document.querySelector("#cron-one-time"),
  cronSave: document.querySelector("#cron-save"),
  cronCancelEdit: document.querySelector("#cron-cancel-edit"),
  cronStatus: document.querySelector("#cron-status"),
  cronHistory: document.querySelector("#cron-history"),
  approveCommand: document.querySelector("#approve-command"),
  cancelCommand: document.querySelector("#cancel-command"),
  commandControls: document.querySelector("#command-controls"),
  approvalPreview: document.querySelector("#approval-preview"),
  chatControls: document.querySelector("#chat-controls"),
  statusLine: document.querySelector("#status-line"),
  loginPanel: document.querySelector("#login-panel"),
  loginForm: document.querySelector("#login-form"),
  webPassword: document.querySelector("#web-password"),
  loginStatus: document.querySelector("#login-status"),
  settingsShellSessionsPanel: document.querySelector('[data-settings-panel="shell-sessions"]'),
  settingsShellSessionsCount: document.querySelector("#settings-shell-sessions-count"),
  settingsShellSessionsList: document.querySelector("#settings-shell-sessions-list"),
  settingsShellSessionsStatus: document.querySelector("#settings-shell-sessions-status"),
  settingsShellSessionsRefresh: document.querySelector("#settings-shell-sessions-refresh"),
  settingsShellSessionsSelectAll: document.querySelector("#settings-shell-sessions-select-all"),
  settingsShellSessionsBulkActions: document.querySelector("#settings-shell-sessions-bulk-actions"),
  settingsShellSessionsSelectedCount: document.querySelector("#settings-shell-sessions-selected-count"),
  settingsShellSessionsKillSelected: document.querySelector("#settings-shell-sessions-kill-selected"),
  shellSessionDialog: document.querySelector("#shell-session-dialog"),
  shellSessionHeading: document.querySelector("#shell-session-heading"),
  shellSessionDetails: document.querySelector("#shell-session-details"),
  shellSessionCommands: document.querySelector("#shell-session-commands"),
  shellSessionOutput: document.querySelector("#shell-session-output"),
  shellSessionStatus: document.querySelector("#shell-session-status"),
  shellSessionTerminate: document.querySelector("#shell-session-terminate"),
  shellSessionDelete: document.querySelector("#shell-session-delete"),
  shellSessionClose: document.querySelector("#shell-session-close"),
};

const viewTransitionPanels = document.querySelectorAll(
  "#login-panel, #home-panel, #chat-panel, #projects-panel, #chats-panel, #settings-panel, [data-settings-panel]",
);
const viewTransitionObserver = new MutationObserver((mutations) => {
  for (const mutation of mutations) {
    const panel = mutation.target;
    if (panel.hidden) continue;
    panel.classList.remove("view-enter");
    requestAnimationFrame(() => {
      if (!panel.hidden) panel.classList.add("view-enter");
    });
  }
});
for (const panel of viewTransitionPanels) {
  viewTransitionObserver.observe(panel, { attributes: true, attributeFilter: ["hidden"] });
  panel.addEventListener("animationend", (event) => {
    if (event.animationName === "view-enter") panel.classList.remove("view-enter");
  });
}

if (window.matchMedia("(max-width: 680px)").matches) {
  document.body.classList.add("sidebar-collapsed");
}

function updateSidebarToggleLabel() {
  const label = document.body.classList.contains("sidebar-collapsed")
    ? "Expand sidebar"
    : "Collapse sidebar";
  elements.sidebarCollapse.setAttribute("aria-label", label);
  elements.sidebarCollapse.title = label;
}

function closeMobileSidebar() {
  if (window.matchMedia("(max-width: 680px)").matches) {
    document.body.classList.add("sidebar-collapsed");
    updateSidebarToggleLabel();
  }
}

updateSidebarToggleLabel();

let configured = false;
let authenticated = false;
let shellSessionRefreshInFlight = false;
let shellSessionRefreshPending = false;
let shellSessionRefreshWaiters = [];
let shellSessionRevision = 0;
let inspectedShellSession = null;
let shellSessionActionInFlight = false;
let shellSessionBulkActionInFlight = false;
const selectedShellSessions = new Set();
let chatBusy = false;
let assistantStreaming = false;
let chatPaused = false;
let queuedMessages = [];
let displayedQueue = null;
let editingQueueId = null;
let queueRevision = -1;
let queueChatId = null;
let defaultOllamaHost = "http://127.0.0.1:11434";
let commandPending = false;
let activeChatId = null;
let latestChatPromptTokens = null;
let configuredModels = [];
let settingsModelIds = [];
let settingsDefaultModel = "";
let activeChatModel = "";
let currentChatProjectId = null;
let settingsModelUsage = {};
let modelSelectionRevision = 0;
let selectedChatId = null;
let hiddenChatsMode = false;
let archivedChatsMode = false;
let readOnlyChat = false;
let pinConfigured = false;
let imageProgressCard = null;
let currentSkillStates = {};
let currentSkillCommands = [];
const selectedSkills = new Map();
let activeSkillSuggestion = 0;
let dismissedSkillQuery = null;
let editingSkillName = null;
let projectEntries = [];
let activeBrainEntryId = null;
let activeWorkspaceProjectId = null;
let savedChatEntries = [];
let selectedChatFiles = [];
let editingProjectId = null;
let editingCronJobId = null;
let allowAll = false;
let allowAllBeforeStartMode = null;
let reasoningEffort = "default";
let operatingMode = "interactive";
let sessionPollGeneration = 0;
let displayedTranscript = "";
let displayedTranscriptStreaming = false;
const UI_MESSAGE_LIMIT = 100;
let showAllMessages = false;
let approvalInFlight = false;
let pendingSubagentApprovalId = null;
let stopRequested = false;
const copyTexts = new WeakMap();
const copyTimers = new WeakMap();
const copyIcon = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="8" y="8" width="12" height="12" rx="2"></rect><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"></path></svg>';
const copiedIcon = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12l4 4L19 6"></path></svg>';

const menuIcons = {
  "home-new-chat": "M4 20h4l10-10-4-4L4 16v4zM13 7l4 4M14 4l2-2 5 5-2 2",
  "home-projects": "M3 7h7l2 2h9v10H3zM3 7V5h7l2 2",
  "home-settings": "M12 3l2 2 3-.5 1 3 2 2-1 3 1 3-2 2-1 3-3-.5-2 2-2-2-3 .5-1-3-2-2 1-3-1-3 2-2 1-3 3 .5zM12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
  "home-hidden-chats": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6zM9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0M4 4l16 16",
  "home-archived-chats": "M3 5h18v4H3zM5 9v10h14V9M10 13h4",
  "home-logout": "M10 4H5v16h5M14 8l4 4-4 4M8 12h10",
  "sidebar-search-toggle": "M10.8 4.5a6.3 6.3 0 1 0 0 12.6 6.3 6.3 0 0 0 0-12.6M16 16l4 4",
  "composer-menu-toggle": "M12 5v14M5 12h14",
  "chat-open": "M4 5h16v14H4zM8 12h8M13 9l3 3-3 3",
  "chat-new": "M12 5v14M5 12h14",
  "chat-rename": "M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3",
  "chat-hide": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6zM9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0",
  "chat-archive": "M3 5h18v4H3zM5 9v10h14V9M10 13h4",
  "chat-delete": "M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13M10 10v7M14 10v7",
  "home-toggle": "M3 11l9-8 9 8M5 10v10h14V10M10 20v-6h4v6",
  "chats-toggle": "M4 5h16v12H9l-5 3z",
  "settings-toggle": "M12 3v3M12 18v3M3 12h3M18 12h3M6 6l2 2M16 16l2 2M18 6l-2 2M8 16l-2 2M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
  "logout-button": "M10 4H5v16h5M14 8l4 4-4 4M8 12h10",
  "settings-close": "M5 5l14 14M19 5L5 19",
  "chats-close": "M5 5l14 14M19 5L5 19",
  "image-lightbox-close": "M5 5l14 14M19 5L5 19",
  "send-button": "M3 4l18 8-18 8 3-8zM6 12h15",
  "break-loop-button": "M6 6h12v12H6z",
  "hide-active-chat": "M3 12s3-6 9-6 9 6 9 6-3 6-9 6-9-6-9-6zM9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0",
  "archive-active-chat": "M3 5h18v4H3zM5 9v10h14V9M10 13h4",
  "add-file-button": "M8 12.5l6.2-6.2a3.2 3.2 0 0 1 4.5 4.5l-8.1 8.1a5 5 0 0 1-7.1-7.1l8.4-8.4",
  "approve-command": "M5 12l4 4L19 6",
  "cancel-command": "M5 5l14 14M19 5L5 19",
  "brain-add": "M12 5v14M5 12h14",
  "save-profile": "M5 4h12l3 3v13H4V4zM8 4v6h8V4M8 20v-6h8v6",
  "reset-host": "M4 12a8 8 0 1 0 3-6M4 4v5h5",
  "save-skill-edit": "M5 4h12l3 3v13H4V4zM8 4v6h8V4M8 20v-6h8v6",
  "cancel-skill-edit": "M5 5l14 14M19 5L5 19",
  "create-skill": "M12 5v14M5 12h14",
  "reload-skills": "M4 12a8 8 0 1 0 3-6M4 4v5h5",
  "cron-cancel-edit": "M5 5l14 14M19 5L5 19",
  "image-gen-check": "M5 12l4 4L19 6",
  "save-settings": "M5 4h12l3 3v13H4V4zM8 4v6h8V4M8 20v-6h8v6",
  "cron-save": "M5 4h12l3 3v13H4V4zM8 4v6h8V4M8 20v-6h8v6",
  "refresh-mcp-controls": "M4 12a8 8 0 1 0 3-6M4 4v5h5",
  "clear-chat-files": "M5 5l14 14M19 5L5 19",
  "hidden-pin-submit": "M5 12l4 4L19 6",
  "hidden-pin-cancel": "M5 5l14 14M19 5L5 19",
};
const tabIcons = {
  general: "M4 7h16M4 17h16M8 4v6M16 14v6",
  "about-me": "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M5 20a7 7 0 0 1 14 0",
  projects: "M3 7h7l2 2h9v10H3zM3 7V5h7l2 2",
  brain: "M12 5a4 4 0 0 0-7 3 4 4 0 0 0 0 7 4 4 0 0 0 7 4 4 4 0 0 0 7-4 4 4 0 0 0 0-7 4 4 0 0 0-7-3v14",
  cronjobs: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7v5l4 2",
  subagents: "M8 3h8v4H8zM12 7v3M5 10h14v8H5zM8 13h.01M16 13h.01M8 18v3M16 18v3",
  "shell-sessions": "M4 5h16v14H4zM7 9l3 3-3 3M12 15h5",
  skills: "M12 3l2.5 5.5L20 9l-4 4 1 7-5-3-5 3 1-7-4-4 5.5-.5z",
  mcp: "M8 3v5M16 3v5M6 8h12v3a6 6 0 0 1-6 6v4",
  "image-gen": "M3 5h18v14H3zM5 17l5-5 3 3 2-2 4 4M16 9h.01",
  patches: "M12 2L4 6v6c0 5.5 3.8 10.7 8 12 4.2-1.3 8-6.5 8-12V6l-8-4zM9 12l2 2 4-4",
};

function setMenuLabel(button, label) {
  button.querySelector(".menu-label").textContent = label;
  button.setAttribute("aria-label", label);
  button.title = label;
  requestAnimationFrame(() => {
    if (button.parentElement) updateMenuLayout(button.parentElement);
  });
}

function updateMenuLayout(menu) {
  if (!menu.matches(".home-actions, .chat-manager-actions")) return;
  if (!menu.clientWidth) return;
  menu.classList.remove("menu-icons-only");
  menu.classList.toggle("menu-icons-only", menu.scrollWidth > menu.clientWidth);
}

function addButtonIcon(button, path, accessibleLabel = button.getAttribute("aria-label") || button.textContent.trim()) {
  if (!path) return;
  const label = button.textContent.trim();
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const iconPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  iconPath.setAttribute("d", path);
  svg.append(iconPath);
  const text = document.createElement("span");
  text.className = "menu-label";
  button.replaceChildren(svg, text);
  setMenuLabel(button, label);
  button.classList.add("icon-button");
  button.setAttribute("aria-label", accessibleLabel);
  if (button.matches(".settings-tab")) {
    button.removeAttribute("title");
  } else {
    button.title = accessibleLabel;
  }
}

for (const button of document.querySelectorAll("button")) {
  addButtonIcon(button, menuIcons[button.id] || tabIcons[button.dataset.tab]);
}

const menuObserver = new ResizeObserver((entries) => {
  for (const { target } of entries) {
    updateMenuLayout(target);
  }
});
document.querySelectorAll(".home-actions, .chat-manager-actions")
  .forEach((menu) => menuObserver.observe(menu));

function setAlwaysMenuIcons(enabled) {
  document.body.classList.toggle("always-menu-icons", enabled);
  document.querySelectorAll(".home-actions, .chat-manager-actions")
    .forEach(updateMenuLayout);
}

function setStatus(element, message) {
  element.textContent = message;
}

function setBreakLoopVisible(visible) {
  elements.breakLoopButton.classList.toggle("is-visible", visible);
  elements.breakLoopButton.setAttribute("aria-hidden", String(!visible));
  elements.breakLoopButton.disabled = !visible;
}

function syncThinkingIndicator() {
  const existing = elements.messages.querySelector(".thinking-indicator");
  if (!chatBusy || assistantStreaming) {
    existing?.remove();
    return;
  }
  if (existing) return;
  const indicator = document.createElement("div");
  indicator.className = "thinking-indicator";
  indicator.setAttribute("role", "status");
  indicator.setAttribute("aria-label", "Assistant is thinking");
  const dot = document.createElement("span");
  dot.className = "thinking-dot";
  indicator.append(dot);
  elements.messages.append(indicator);
}

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);
}

function highlightCode(code) {
  const keywords = /\b(?:and|as|async|await|break|case|catch|class|const|continue|def|del|elif|else|except|export|extends|false|finally|for|from|function|if|import|in|let|new|null|of|or|pass|print|raise|return|self|static|switch|this|throw|true|try|var|while|with|yield)\b/;
  const tokenPattern = /(\/\/[^\n]*|#[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b/g;
  return code.replace(tokenPattern, (token, comment, string) => {
    let tokenClass = "";
    if (comment) {
      tokenClass = "token-comment";
    } else if (string) {
      tokenClass = "token-string";
    } else if (/^\d/.test(token)) {
      tokenClass = "token-number";
    } else if (keywords.test(token)) {
      tokenClass = "token-keyword";
    }
    return tokenClass ? `<span class="${tokenClass}">${token}</span>` : token;
  });
}

function renderInlineMarkdown(escapedText, tokens = []) {
  const protect = (html) => {
    const token = `<loa-markdown-token-${tokens.length}>`;
    tokens.push(html);
    return token;
  };
  let html = escapedText.replace(/`([^`\n]+)`/g, (_match, code) =>
    protect(`<code class="inline-code">${code}</code>`),
  );
  html = html.replace(/\[([^\]]+)\]\(([^()\s]+)\)/g, (match, label, href) => {
    if (!/^(https?:\/\/|mailto:)/i.test(href)) {
      return match;
    }
    return protect(
      `<a href="${href}" target="_blank" rel="noopener">${renderInlineMarkdown(label, tokens)}</a>`,
    );
  });
  html = html.replace(/(^|[\s(])((?:https?:\/\/)[^\s<]+)/gi, (_match, prefix, url) => {
    let href = url;
    let suffix = "";
    while (/[\.,!?;:]$/.test(href)) {
      suffix = href.slice(-1) + suffix;
      href = href.slice(0, -1);
    }
    while (
      href.endsWith(")")
      && (href.match(/\(/g) || []).length < (href.match(/\)/g) || []).length
    ) {
      suffix = ")" + suffix;
      href = href.slice(0, -1);
    }
    return `${prefix}<a href="${href}" target="_blank" rel="noopener noreferrer">${href}</a>${suffix}`;
  });
  html = html.replace(/\*\*(.+?)\*\*|__(.+?)__/g, (_match, a, b) =>
    `<strong>${a || b}</strong>`,
  );
  html = html.replace(/(^|[^\w])\*([^*\n]+)\*(?!\w)/g, "$1<em>$2</em>");
  html = html.replace(/(^|[^\w])_([^_\n]+)_(?!\w)/g, "$1<em>$2</em>");
  return tokens.reduce(
    (result, token, index) => result.replaceAll(`<loa-markdown-token-${index}>`, token),
    html,
  );
}

function isHorizontalRule(line) {
  return /^\s*(?:-{3,}|_{3,}|\*{3,})\s*$/.test(line);
}

function isListItem(line) {
  return /^\s*(?:[-+*]\s+|\d+[.)]\s+)/.test(line);
}

function tableCells(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function isTableDelimiter(line) {
  const cells = tableCells(line);
  return cells.length > 0 && cells.every((cell) => /^:?-{3,}:?$/.test(cell));
}

function isBlockStart(lines, index) {
  const line = lines[index];
  return (
    /^\s*```/.test(line)
    || /^#{1,4}\s+/.test(line)
    || isHorizontalRule(line)
    || /^\s*&gt;/.test(line)
    || isListItem(line)
    || (line.includes("|") && index + 1 < lines.length && isTableDelimiter(lines[index + 1]))
  );
}

function renderMarkdownBlocks(escapedText, codeTexts) {
  const lines = escapedText.split("\n");
  const blocks = [];
  let index = 0;
  while (index < lines.length) {
    const line = lines[index];
    if (!line.trim()) {
      index += 1;
      continue;
    }

    const fence = line.match(/^\s*```([^\s`]*)/);
    if (fence) {
      index += 1;
      const codeLines = [];
      while (index < lines.length && !/^\s*```/.test(lines[index])) {
        codeLines.push(lines[index]);
        index += 1;
      }
      const closed = index < lines.length;
      if (closed) {
        index += 1;
      }
      const language = /^[\w+-]{1,30}$/.test(fence[1]) ? fence[1] : "";
      let code = codeLines.join("\n");
      if (closed && code.endsWith("\r")) code = code.slice(0, -1);
      codeTexts.push(code.replace(/&(?:amp|lt|gt|quot|#39);/g, (entity) => ({
        "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'",
      })[entity]));
      blocks.push(
        `<div class="code-block"><div class="code-toolbar"><span>${language}</span><button class="copy-code" type="button">Copy</button></div><pre><code>${highlightCode(code)}</code></pre></div>`,
      );
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.+?)\s*#*\s*$/);
    if (heading) {
      const level = heading[1].length;
      blocks.push(`<h${level}>${renderInlineMarkdown(heading[2])}</h${level}>`);
      index += 1;
      continue;
    }

    if (isHorizontalRule(line)) {
      blocks.push("<hr>");
      index += 1;
      continue;
    }

    if (/^\s*&gt;/.test(line)) {
      const quoteLines = [];
      while (index < lines.length && /^\s*&gt;/.test(lines[index])) {
        quoteLines.push(lines[index].replace(/^\s*&gt;\s?/, ""));
        index += 1;
      }
      blocks.push(`<blockquote>${renderMarkdownBlocks(quoteLines.join("\n"), codeTexts)}</blockquote>`);
      continue;
    }

    if (isListItem(line)) {
      const ordered = /^\s*\d+[.)]\s+/.test(line);
      const tag = ordered ? "ol" : "ul";
      const items = [];
      while (index < lines.length) {
        const match = lines[index].match(/^\s*(?:[-+*]\s+|\d+[.)]\s+)(.*)$/);
        if (!match || /^\s*\d+[.)]\s+/.test(lines[index]) !== ordered) {
          break;
        }
        items.push(`<li>${renderInlineMarkdown(match[1])}</li>`);
        index += 1;
      }
      blocks.push(`<${tag}>${items.join("")}</${tag}>`);
      continue;
    }

    if (line.includes("|") && index + 1 < lines.length && isTableDelimiter(lines[index + 1])) {
      const headers = tableCells(line);
      index += 2;
      const rows = [];
      while (index < lines.length && lines[index].includes("|") && lines[index].trim()) {
        rows.push(tableCells(lines[index]));
        index += 1;
      }
      const head = headers.map((cell) => `<th>${renderInlineMarkdown(cell)}</th>`).join("");
      const body = rows.map((row) =>
        `<tr>${headers.map((_header, column) => `<td>${renderInlineMarkdown(row[column] || "")}</td>`).join("")}</tr>`,
      ).join("");
      blocks.push(`<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`);
      continue;
    }

    const paragraph = [line];
    index += 1;
    while (index < lines.length && lines[index].trim() && !isBlockStart(lines, index)) {
      paragraph.push(lines[index]);
      index += 1;
    }
    blocks.push(`<p>${renderInlineMarkdown(paragraph.join("\n").replace(/\n/g, "<br>"))}</p>`);
  }
  return blocks.join("");
}

function renderMarkdown(source, codeTexts) {
  return renderMarkdownBlocks(escapeHTML(source), codeTexts);
}

async function api(path, payload) {
  const response = await fetch(path, {
    method: payload === undefined ? "GET" : "POST",
    headers: {
      ...(payload === undefined ? {} : { "Content-Type": "application/json" }),
    },
    ...(payload === undefined ? {} : { body: JSON.stringify(payload) }),
  });
  const result = await response.json();
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) authenticated = false;
    const error = new Error(result.error || `Request failed with status ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  return result;
}

async function apiWithBusyRetry(path) {
  try {
    return await api(path);
  } catch (error) {
    if (error.status !== 503) throw error;
    await new Promise((resolve) => setTimeout(resolve, 300));
    return api(path);
  }
}

function appendGeneratedImage(message, autoScroll = true) {
  const ui = message.ui || {};
  const filename = ui.filename || "";
  const imageUrl = ui.image_url || "";
  if (!/^[a-f0-9]{32}\.png$/.test(filename) || imageUrl !== `/api/images/${filename}`) {
    return false;
  }
  const item = document.createElement("article");
  item.className = "message assistant image-message";
  const card = document.createElement("section");
  card.className = "generated-image-card";
  const preview = document.createElement("button");
  preview.type = "button";
  preview.className = "image-preview";
  preview.setAttribute("aria-label", "Open generated image preview");
  const image = document.createElement("img");
  image.src = imageUrl;
  image.alt = ui.prompt || "Generated image";
  preview.append(image);
  const caption = document.createElement("p");
  caption.className = "image-caption";
  caption.textContent = ui.prompt || "Generated image";
  const metadata = document.createElement("small");
  metadata.className = "image-provider";
  metadata.textContent = `Generated with ${ui.provider || "image provider"}`;
  const download = document.createElement("a");
  download.className = "quiet-button image-download";
  download.href = imageUrl;
  download.download = filename;
  download.textContent = "Download PNG";
  card.append(preview, caption, metadata, download);
  item.append(card);
  elements.messages.append(item);
  if (autoScroll) scrollMessages(false);
  return true;
}

function clearImageGenerationProgress() {
  imageProgressCard?.article.remove();
  imageProgressCard = null;
}

function showImageGenerationProgress(progress) {
  const shouldAutoScroll = isNearMessagesBottom();
  const filename = progress.filename || "";
  if (!/^[a-f0-9]{32}\.png$/.test(filename)) {
    return;
  }
  if (!imageProgressCard || imageProgressCard.filename !== filename) {
    clearImageGenerationProgress();
    const article = document.createElement("article");
    article.className = "message assistant image-message";
    const card = document.createElement("section");
    card.className = "generated-image-card";
    const preview = document.createElement("button");
    preview.type = "button";
    preview.className = "image-preview";
    preview.setAttribute("aria-label", "Open live Stable Diffusion preview");
    const image = document.createElement("img");
    image.alt = "Live Stable Diffusion preview";
    preview.append(image);
    const caption = document.createElement("p");
    caption.className = "image-caption";
    caption.textContent = "Stable Diffusion live preview";
    const progressBar = document.createElement("progress");
    const status = document.createElement("small");
    status.className = "image-provider";
    card.append(preview, caption, progressBar, status);
    article.append(card);
    elements.messages.append(article);
    imageProgressCard = {
      article,
      filename,
      image,
      progressBar,
      status,
      lastUpdate: "",
    };
  }

  const step = Number.isInteger(progress.step) ? progress.step : 0;
  const stepCount = Number.isInteger(progress.step_count) && progress.step_count > 0
    ? progress.step_count
    : 1;
  const update = `${step}:${progress.status || ""}`;
  if (imageProgressCard.lastUpdate === update) {
    return;
  }
  imageProgressCard.lastUpdate = update;
  imageProgressCard.progressBar.max = stepCount;
  imageProgressCard.progressBar.value = Math.min(step, stepCount);
  imageProgressCard.status.textContent = step > 0
    ? `${progress.status || "Denoising"} — step ${step}/${stepCount}`
    : progress.status || "Preparing Core ML model";
  if (step > 0) {
    imageProgressCard.image.src = `/api/images/${filename}?step=${step}`;
  }
  if (shouldAutoScroll) scrollMessages(false);
}

async function pollImageGenerationProgress(shouldStop) {
  while (!shouldStop()) {
    try {
      const progress = await api(`/api/image-progress?tick=${Date.now()}`);
      if (progress.active) {
        showImageGenerationProgress(progress);
      }
    } catch (error) {
      if (!shouldStop()) {
        setStatus(elements.connectionStatus, `Image progress unavailable: ${error.message}`);
      }
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 120));
  }
}

function toolActivity(message) {
  const toolName = String(message.tool_name || "").replaceAll("_", " ");
  const summary = String(message.ui?.summary || "").replace(/^TASK:\s*/i, "");
  const name = `${toolName} ${summary}`.toLocaleLowerCase();
  let verb = "Inspected";
  let category = "tool";
  if (/\bsession\b/.test(name)) {
    category = "session";
  } else if (/\b(command|shell|exec)\b/.test(name)) {
    verb = "Ran";
    category = "command";
  } else if (/\b(search|find|web)\b/.test(name)) {
    verb = "Searched";
    category = "search";
  } else if (/\b(rename|renamed)\b/.test(name)) {
    verb = "Renamed";
    category = "file";
  } else if (/\b(delete|deleted)\b/.test(name)) {
    verb = "Deleted";
    category = "file";
  } else if (/\b(edit|write|create|append|patch|replace|update)\b/.test(name)) {
    verb = "Wrote";
    category = "file";
  } else if (/\b(read|file|open)\b/.test(name)) {
    verb = "Read";
    category = "file";
  } else if (/\bactivate|load skill\b/.test(name)) {
    verb = "Activated";
  }
  const summaryMatch = summary.match(/^(Ran|Read|Searched|Inspected|Edited|Wrote|Created|Appended|Patched|Replaced|Renamed|Deleted|Activated)\b(?:\s*[:,-]?\s*)?/i);
  if (summaryMatch) verb = summaryMatch[1][0].toUpperCase() + summaryMatch[1].slice(1).toLowerCase();
  const detail = summaryMatch
    ? summary.slice(summaryMatch[0].length).trim() || toolName || category
    : summary.trim() || toolName || "tool";
  const noun = category === "command" ? "command"
    : category === "file" ? "file"
      : category === "search" ? "search"
        : category === "session" ? "session" : "tool";
  const output = message.ui?.details || message.content || "";
  return {
    verb,
    category,
    noun,
    detail,
    output,
    input: message.ui?.arguments ?? message.ui?.input,
    failed: message.ui?.status === "failed" || /\b(error|failed|denied)\b/i.test(output),
    running: message.ui?.running === true || message.ui?.status === "running",
    duration: message.ui?.duration_ms ?? message.ui?.duration,
  };
}

function updateToolRoundSummary(round, entries) {
  const totals = new Map();
  const failures = entries.filter((entry) => entry.dataset.failed === "true").length;
  for (const entry of entries) {
    const key = `${entry.dataset.verb.toLowerCase()}\u0000${entry.dataset.category}\u0000${entry.dataset.noun}`;
    totals.set(key, (totals.get(key) || 0) + 1);
  }
  const parts = [...totals].map(([key, count]) => {
    const [verb, , noun] = key.split("\u0000");
    return `${verb} ${count} ${noun}${count === 1 ? "" : "s"}`;
  });
  const label = parts.join(", ");
  const summary = round.querySelector(".tool-round-summary");
  summary.replaceChildren();
  summary.append(document.createTextNode(
    label ? `${label[0].toUpperCase()}${label.slice(1)}` : "Completed tools",
  ));
  if (failures) {
    const failureCount = document.createElement("span");
    failureCount.className = "tool-failure-count";
    failureCount.textContent = ` (${failures} failed)`;
    summary.append(failureCount);
  }
}

function appendToolMessage(item) {
  const previous = elements.messages.lastElementChild;
  if (previous?.matches("details.tool-round")) {
    const list = previous.querySelector(".tool-round-items");
    list.append(item);
    updateToolRoundSummary(previous, [...list.querySelectorAll(":scope > .message.tool")]);
    return;
  }
  if (previous?.matches(".message.tool")) {
    const round = document.createElement("details");
    round.className = "tool-round";
    const summary = document.createElement("summary");
    summary.className = "tool-round-heading";
    const label = document.createElement("span");
    label.className = "tool-round-summary";
    summary.append(label);
    const list = document.createElement("div");
    list.className = "tool-round-items";
    elements.messages.insertBefore(round, previous);
    round.append(summary, list);
    list.append(previous, item);
    updateToolRoundSummary(round, [previous, item]);
    return;
  }
  elements.messages.append(item);
}

function createToolIcon(category, running, failed) {
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("fill", "none");
  icon.setAttribute("aria-hidden", "true");
  icon.classList.add("tool-icon");
  if (running) icon.classList.add("is-running");
  if (failed) icon.classList.add("is-error");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", category === "search"
    ? "M10.8 4.5a6.3 6.3 0 1 0 0 12.6 6.3 6.3 0 0 0 0-12.6M16 16l4 4"
    : category === "file"
      ? "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h5"
      : "M14.7 6.3a5 5 0 0 0-6.4 6.4L3 18l3 3 5.3-5.3a5 5 0 0 0 6.4-6.4L14 12l-2-2z");
  path.setAttribute("stroke", "currentColor");
  path.setAttribute("stroke-width", "1.7");
  path.setAttribute("stroke-linecap", "round");
  path.setAttribute("stroke-linejoin", "round");
  icon.append(path);
  return icon;
}

function appendMessage(message, { streaming = false, autoScroll = true } = {}) {
  if (
    message.ui?.subagent_nudge === true
    || message.ui?.subagent_completion === true
    || message.ui?.subagent_loa === true
  ) {
    return;
  }

  const item = document.createElement("article");
  item.className = `message ${message.role}${streaming ? " streaming" : ""}`;
  if (message.ui?.subagent_loa === true) {
    item.classList.add("subagent-loa");
  }
  if (message.role === "assistant" && message.ui?.usage) {
    item.title = usageBreakdown(message.ui.usage);
  } else if (message.role === "tool" && message.ui?.request_usage) {
    item.title = `Model request: ${usageBreakdown(message.ui.request_usage)}`;
  }
  if (message.role === "tool" && message.ui?.type === "image") {
    if (appendGeneratedImage(message, autoScroll)) {
      return;
    }
  }
  if (message.role === "tool") {
    item.classList.add("tool");
    const activity = toolActivity(message);
    item.dataset.verb = activity.verb;
    item.dataset.category = activity.category;
    item.dataset.noun = activity.noun;
    item.dataset.failed = String(activity.failed);
    const block = document.createElement("details");
    block.className = "tool-step";
    const summary = document.createElement("summary");
    summary.className = "tool-step-summary";
    const details = document.createElement("pre");
    details.className = "tool-output";
    const verb = document.createElement("strong");
    verb.className = "tool-verb";
    verb.textContent = activity.verb;
    const detail = document.createElement("span");
    detail.className = "tool-detail";
    detail.textContent = activity.detail;
    summary.append(createToolIcon(activity.category, activity.running, activity.failed), verb, detail);
    if (Number.isFinite(activity.duration)) {
      const duration = document.createElement("span");
      duration.className = "tool-duration";
      duration.textContent = `${activity.duration < 1000
        ? `${Math.round(activity.duration)} ms`
        : `${(activity.duration / 1000).toFixed(1)} s`}`;
      summary.append(duration);
    }
    details.textContent = [
      activity.input === undefined
        ? ""
        : `Input:\n${typeof activity.input === "string" ? activity.input : JSON.stringify(activity.input, null, 2)}\n\n`,
      `Output:\n${activity.output}`,
    ].join("");
    block.append(summary, details);
    item.append(block);
    appendToolMessage(item);
    if (autoScroll) scrollMessages(false);
    return;
  }
  const author = {
    user: "You",
    assistant: elements.statusLine.textContent.split(" | ")[0] || "LOA",
  }[message.role];
  const subagentName = message.ui?.subagent_name
    ? `${message.ui.subagent_name} (Subagent)`
    : "Subagent";
  const visibleAuthor = message.ui?.subagent_loa === true && message.role === "user"
    ? subagentName
    : author;
  if (message.role === "assistant") {
    const codeTexts = [];
    const authorLabel = document.createElement("span");
    authorLabel.className = "message-author";
    authorLabel.textContent = `${visibleAuthor}:`;
    const body = document.createElement("div");
    body.className = "markdown-body";
    body.innerHTML = renderMarkdown(message.content || "", codeTexts);
    item.append(authorLabel);
    if (message.ui?.thinking) {
      const thought = document.createElement("details");
      thought.className = "tool-round";
      thought.open = streaming && message.ui.thinking_active === true;
      const summary = document.createElement("summary");
      summary.textContent = thought.open ? "Thinking..." : "Thought";
      thought.addEventListener("toggle", () => {
        summary.textContent = streaming && message.ui.thinking_active ? "Thinking..." : "Thought";
      });
      const text = document.createElement("pre");
      text.className = "tool-output";
      text.textContent = message.ui.thinking;
      thought.append(summary, text);
      item.append(thought);
    }
    if (message.content) item.append(body);
    item.querySelectorAll(".copy-code").forEach((button, index) => {
      copyTexts.set(button, codeTexts[index]);
    });
  } else {
    item.textContent = visibleAuthor ? `${visibleAuthor}: ${message.content}` : message.content;
    if (message.role === "user" && Array.isArray(message.attachments) && message.attachments.length) {
      const attachments = document.createElement("div");
      attachments.className = "message-attachments";
      for (const attachment of message.attachments) {
        const chip = document.createElement("span");
        chip.className = "attachment-chip";
        chip.textContent = attachment.filename || "Attached file";
        attachments.append(chip);
      }
      item.append(attachments);
    }
  }
  if (message.role === "assistant" || message.role === "user") {
    const group = document.createElement("div");
    group.className = `message-group ${message.role}`;
    const copy = document.createElement("button");
    copy.type = "button";
    copy.className = "copy-message";
    copy.innerHTML = copyIcon;
    copy.setAttribute("aria-label", "Copy message");
    copy.setAttribute("aria-live", "polite");
    copy.title = "Copy message";
    copyTexts.set(copy, message.content || "");
    group.append(item, copy);
    elements.messages.append(group);
  } else {
    elements.messages.append(item);
  }

  if (autoScroll) scrollMessages(false);
}

function visibleTranscript(transcript, showAll = showAllMessages) {
  return showAll ? transcript : transcript.slice(-UI_MESSAGE_LIMIT);
}

function renderVisibleTranscript(transcript, streamingAssistant = false, autoScroll = false) {
  elements.messages.replaceChildren();
  if (!showAllMessages && transcript.length > UI_MESSAGE_LIMIT) {
    const showMore = document.createElement("button");
    showMore.type = "button";
    showMore.className = "quiet-button show-more-messages";
    showMore.textContent = "Show more";
    showMore.addEventListener("click", () => {
      showAllMessages = true;
      let fullTranscript = [];
      try {
        fullTranscript = displayedTranscript ? JSON.parse(displayedTranscript) : [];
      } catch {
        fullTranscript = transcript;
      }
      renderVisibleTranscript(fullTranscript, displayedTranscriptStreaming, false);
      elements.messages.scrollTop = 0;
    });
    elements.messages.append(showMore);
  }
  const visible = visibleTranscript(transcript);
  visible.forEach((message, index) => {
    appendMessage(message, {
      streaming: Boolean(
        streamingAssistant
        && index === visible.length - 1
        && message.role === "assistant"
      ),
      autoScroll,
    });
  });
}

function usageBreakdown(usage) {
  const count = (value) => Number.isInteger(value) ? value.toLocaleString("en-US") : "N/A";
  const amount = (value) => {
    if (!Number.isFinite(value)) return "N/A";
    if (value !== 0 && value < 0.00000001) return value.toExponential(2);
    return value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 8 });
  };
  const money = (value) => Number.isFinite(value) ? `$${amount(value)}` : "N/A";
  const total = Number.isInteger(usage.prompt_tokens) && Number.isInteger(usage.completion_tokens)
    ? usage.prompt_tokens + usage.completion_tokens : null;
  return `Prompt: ${count(usage.prompt_tokens)}; Completion: ${count(usage.completion_tokens)}; Cached: ${count(usage.cached_tokens)}; Total: ${count(total)}; Estimated cost: ${money(usage.cost_usd)}; Estimated credits: ${amount(usage.credits)}`;
}

function updateChatUsage(usage, telemetry) {
  const chat = telemetry?.chat || usage || {};
  const count = (value) => Number.isInteger(value) ? value.toLocaleString("en-US") : "N/A";
  const prompt = chat.current_prompt_tokens;
  latestChatPromptTokens = Number.isInteger(prompt) && prompt > 0 ? prompt : null;
  const limit = chat.context_limit;
  const fill = Number.isInteger(prompt) && Number.isInteger(limit) && limit > 0
    ? prompt / limit * 100 : null;
  const cached = Number.isInteger(chat.cached_tokens) ? chat.cached_tokens : null;
  elements.chatUsage.textContent = `Latest prompt: ${count(prompt)} / ${count(limit)}${cached === null ? "" : ` · Cache ${count(cached)}`}`;
  elements.chatUsage.classList.toggle("usage-warning", fill !== null && fill > 80);
  elements.chatUsage.style.setProperty("--usage-fill", `${fill === null ? 0 : Math.min(fill, 100)}%`);
  elements.chatUsage.title = chat.context_estimated
    ? "Context fill uses the fallback limit; configure the model limit in Settings."
    : "Context fill uses the most recent reported prompt token count.";
  for (const child of [...elements.usageBreakdown.children]) {
    if (child !== elements.compactConversation) child.remove();
  }
  for (const [label, value] of [
    ["Chat", chat], ["Server session", telemetry?.session || {}],
    ["Overall", telemetry?.overall || {}],
  ]) {
    const row = document.createElement("p");
    row.textContent = `${label}: ${usageBreakdown(value)}`;
    elements.usageBreakdown.append(row);
  }
  const contextRow = document.createElement("p");
  contextRow.textContent = `Latest prompt: ${count(prompt)} / ${count(limit)} tokens${chat.context_estimated ? " (fallback limit)" : ""}`;
  elements.usageBreakdown.append(contextRow);
}

elements.compactConversation?.addEventListener("click", async () => {
  if (!activeChatId || readOnlyChat || chatBusy || assistantStreaming) return;
  const button = elements.compactConversation;
  button.disabled = true;
  button.textContent = "Compacting...";
  try {
    const result = await api("/api/chat/compact", {
      chat_id: activeChatId,
      current_tokens: latestChatPromptTokens,
    });
    const current = Number.isInteger(result.current_tokens) ? result.current_tokens : null;
    const compacted = Number.isInteger(result.compacted_tokens) ? result.compacted_tokens : null;
    setStatus(elements.statusLine, current !== null && compacted !== null
      ? `Conversation compacted: ${current.toLocaleString("en-US")} -> ${compacted.toLocaleString("en-US")} tokens`
      : "Conversation compacted");
    const popover = button.closest("details");
    if (popover) popover.open = false;
    await openChat(activeChatId);
  } catch (error) {
    setStatus(elements.statusLine, error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Compact conversation";
  }
});

let userScrolledUp = false;
elements.messages?.addEventListener("scroll", () => {
  const dist = elements.messages.scrollHeight - elements.messages.scrollTop - elements.messages.clientHeight;
  if (dist > 40) {
    userScrolledUp = true;
  } else if (dist <= 8) {
    userScrolledUp = false;
  }
}, { passive: true });

function isNearMessagesBottom() {
  if (typeof userScrolledUp === "boolean" && userScrolledUp) return false;
  return elements.messages.scrollHeight
    - elements.messages.scrollTop
    - elements.messages.clientHeight <= 48;
}

function scrollMessages(smooth) {
  elements.messages.scrollTo({
    top: elements.messages.scrollHeight,
    behavior: smooth ? "smooth" : "auto",
  });
}

let pendingMessageScrollFrame = null;
function scheduleMessageScroll(scrollTop, followBottom) {
  if (typeof cancelAnimationFrame === "function" && pendingMessageScrollFrame !== null) {
    cancelAnimationFrame(pendingMessageScrollFrame);
  }
  pendingMessageScrollFrame = requestAnimationFrame(() => {
    pendingMessageScrollFrame = null;
    if (followBottom) {
      userScrolledUp = false;
      scrollMessages(false);
    } else {
      elements.messages.scrollTop = Math.max(0, scrollTop);
    }
  });
}

async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // Clipboard access may be denied on non-secure origins.
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.className = "copy-fallback";
  textarea.addEventListener("copy", (event) => {
    if (event.clipboardData) {
      event.clipboardData.setData("text/plain", text);
      event.preventDefault();
    }
  }, { once: true });
  document.body.append(textarea);
  textarea.select();
  try {
    if (!document.execCommand("copy")) {
      throw new Error("Copy command failed.");
    }
  } finally {
    textarea.remove();
  }
}

elements.messages.addEventListener("click", async (event) => {
  const imagePreview = event.target.closest?.("button.image-preview");
  if (imagePreview) {
    const image = imagePreview.querySelector("img");
    if (image) {
      elements.imageLightboxImage.src = image.src;
      elements.imageLightboxImage.alt = image.alt;
      elements.imageLightbox.showModal();
    }
    return;
  }
  const button = event.target.closest?.("button.copy-code, button.copy-message");
  if (!button) {
    return;
  }
  const text = copyTexts.get(button);
  if (text === undefined) {
    return;
  }
  try {
    await copyText(text);
    clearTimeout(copyTimers.get(button));
    if (button.classList.contains("copy-message")) {
      button.innerHTML = copiedIcon;
      button.setAttribute("aria-label", "Copied");
      button.title = "Copied";
    } else {
      button.textContent = "Copied";
    }
    copyTimers.set(button, setTimeout(() => {
      if (button.classList.contains("copy-message")) {
        button.innerHTML = copyIcon;
        button.setAttribute("aria-label", "Copy message");
        button.title = "Copy message";
      } else {
        button.textContent = "Copy";
      }
    }, 1500));
  } catch (error) {
    setStatus(elements.connectionStatus, `Could not copy text: ${error.message}`);
  }
});

elements.imageLightboxClose.addEventListener("click", () => {
  elements.imageLightbox.close();
});

elements.imageLightbox.addEventListener("click", (event) => {
  if (event.target === elements.imageLightbox) {
    elements.imageLightbox.close();
  }
});

function pendingActionText(action) {
  const sections = [`Reason: ${action.reason || "Review this action before approving it."}`];
  if (action.type === "shell_command") {
    sections.push(`Shell session: ${action.shell_session || "default"}\nCommand:\n${action.command || ""}`);
  } else if (action.type === "applescript") {
    sections.push(`AppleScript:\n${action.script || ""}`);
  } else if (action.type === "file_write") {
    sections.push(
      `File: ${action.path || ""}\nMode: ${action.mode || ""}\nPreview:\n${action.preview || ""}`,
    );
  } else if (action.type === "file_rename") {
    sections.push(
      `From: ${action.path || ""}\nTo: ${action.new_path || ""}\nPreview:\n${action.preview || ""}`,
    );
  } else if (action.type === "file_delete") {
    sections.push(
      `File: ${action.path || ""}\nPreview:\n${action.preview || ""}`,
    );
  } else if (action.type === "mcp_tool" || action.type === "skill_tool") {
    sections.push(
      `Tool: ${action.remote_tool_name || action.tool_name || ""}\nServer: ${action.server_name || "User skill"}\nArguments:\n${JSON.stringify(action.arguments || {}, null, 2)}`,
    );
  } else if (action.type === "tool_call" || action.type === "brain_forget") {
    sections.push(
      `Tool: ${action.tool_name || ""}\nArguments:\n${JSON.stringify(action.arguments || {}, null, 2)}`,
    );
  } else if (action.type === "cron_job") {
    const args = action.arguments || {};
    const enabledState = args.operation === "toggle"
      ? `\nProposed enabled state: ${args.enabled ? "enabled" : "disabled"}`
      : "";
    const preApproved = args.auto_approve !== false;
    sections.push(
      `Operation: ${args.operation || "scheduled job"}\nName: ${args.name || "existing job"}\nTrigger: ${cronTriggerDescription(args)}\nCooldown: ${args.cooldown_seconds ?? 60} seconds\nTarget action / prompt:\n${args.payload || "Not specified"}\nAction type: ${args.action_type || "prompt"}\nPre-approved execution: ${
        preApproved ? "Yes (runs automatically without further prompts)" : "No"
      }\n${args.one_time || args.run_once ? "[ONE-TIME] Yes; disable after first execution." : "One-time: No"}${enabledState}\n\nWARNING: If approved, this job may run automatically in the background.`,
    );
  }
  return sections.join("\n\n");
}

let displayedPendingAction = "";

function showPendingAction(action, autoScroll = true) {
  const nextId = action.subagent_id || null;
  const snapshot = JSON.stringify(action);
  const alreadyShowing = commandPending
    && pendingSubagentApprovalId === nextId
    && snapshot === displayedPendingAction
    && !elements.commandControls.hidden;
  commandPending = true;
  pendingSubagentApprovalId = nextId;
  displayedPendingAction = snapshot;
  setStatus(elements.connectionStatus, "Approval required");
  if (!alreadyShowing) {
    const heading = document.createElement("strong");
    heading.textContent = pendingSubagentApprovalId
      ? `Subagent approval required: ${action.type || "action"}`
      : `Approval required: ${action.type || "action"}`;
    const block = document.createElement("details");
    const summary = document.createElement("summary");
    const details = document.createElement("pre");
    summary.textContent = "Review action details";
    details.textContent = pendingActionText(action);
    block.append(summary, details);
    elements.approvalPreview.replaceChildren(heading, block);
    elements.commandControls.hidden = false;
    if (autoScroll) {
      elements.commandControls.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }
  setBusy(false);
}

function setBusy(busy, paused = false) {
  const stateChanged = chatBusy !== busy || chatPaused !== Boolean(busy && paused);
  const wasNearBottom = isNearMessagesBottom();
  const distanceFromBottom = elements.messages.scrollHeight - elements.messages.scrollTop;
  chatBusy = busy;
  document.body.classList.toggle("chat-responding", busy);
  if (!busy) assistantStreaming = false;
  elements.connectionStatus.classList.toggle("is-running", busy);
  chatPaused = Boolean(busy && paused);
  elements.sendButton.disabled = !configured || commandPending;
  elements.sendButton.textContent = "Send";
  elements.messageInput.disabled = !configured || commandPending;
  elements.chatFiles.disabled = busy || !configured || commandPending;
  elements.addFileButton.disabled = busy || !configured || commandPending;
  elements.clearChatFiles.disabled = busy || !configured || commandPending;
  elements.homeToggle.disabled = busy || commandPending;
  elements.settingsToggle.disabled = busy || commandPending;
  elements.chatsToggle.disabled = busy || commandPending;
  elements.logoutButton.disabled = busy || commandPending;
  elements.modelPill.disabled = busy || readOnlyChat || configuredModels.length < 2;
  if (elements.compactConversation) {
    elements.compactConversation.disabled = busy || readOnlyChat || commandPending;
  }
  elements.steerButton.hidden = !busy;
  elements.pausedControls.hidden = !chatPaused;
  setBreakLoopVisible(busy || commandPending);
  syncThinkingIndicator();
  if (stateChanged) {
    requestAnimationFrame(() => {
      if (wasNearBottom) {
        scrollMessages(false);
      } else {
        elements.messages.scrollTop = Math.max(
          0,
          elements.messages.scrollHeight - distanceFromBottom,
        );
      }
    });
  }
}

function renderQueue(queue = [], revision = null, force = false) {
  if (queueChatId !== activeChatId) {
    queueChatId = activeChatId;
    displayedQueue = null;
    editingQueueId = null;
    queueRevision = -1;
  }
  if (Number.isInteger(revision) && revision < queueRevision) return;
  if (Number.isInteger(revision)) queueRevision = revision;
  const nextQueue = Array.isArray(queue) ? queue : [];
  const snapshot = JSON.stringify(nextQueue);
  if (!force && snapshot === displayedQueue) return;
  const editor = editingQueueId
    ? elements.queueBar.querySelector(".queue-item-edit")?.closest(".queue-item")
    : null;
  queuedMessages = nextQueue;
  displayedQueue = snapshot;
  elements.queueBar.replaceChildren();
  elements.queueBar.hidden = queuedMessages.length === 0;
  if (!queuedMessages.length) {
    editingQueueId = null;
    return;
  }

  const heading = document.createElement("span");
  heading.textContent = `Queued (${queuedMessages.length})`;
  elements.queueBar.append(heading);
  for (const queued of queuedMessages) {
    if (editor && queued.id === editingQueueId) {
      elements.queueBar.append(editor);
      continue;
    }
    const item = document.createElement("div");
    item.className = "queue-item";
    item.dataset.queueId = queued.id;
    const mode = document.createElement("span");
    mode.className = "queue-item-mode";
    mode.textContent = queued.mode === "steer" ? "Steer" : "Queued";
    const text = document.createElement("span");
    text.className = "queue-item-text";
    text.textContent = queued.message;
    item.append(mode, text);
    for (const [action, label] of [
      ["edit", "Edit"],
      ["remove", "Remove"],
      ...(queued.mode === "queue" ? [["promote", "Promote"]] : []),
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "quiet-button";
      button.dataset.queueAction = action;
      button.textContent = label;
      item.append(button);
    }
    elements.queueBar.append(item);
  }
  if (!queuedMessages.some((item) => item.id === editingQueueId)) editingQueueId = null;
}

function updateChatFileSelection() {
  selectedChatFiles.push(...elements.chatFiles.files);
  elements.chatFiles.value = "";
  elements.chatFileNames.replaceChildren();
  for (const file of selectedChatFiles) {
    const chip = document.createElement("span");
    chip.className = "attachment-chip";
    chip.textContent = file.name;
    elements.chatFileNames.append(chip);
  }
  elements.clearChatFiles.hidden = selectedChatFiles.length === 0;
}

function clearChatFileSelection() {
  selectedChatFiles = [];
  elements.chatFiles.value = "";
  updateChatFileSelection();
}

function updateAllowAll(enabled) {
  allowAll = enabled;
  elements.allowAllButton.setAttribute("aria-pressed", String(enabled));
  elements.allowAllIndicator.hidden = !enabled;
}

function updateOperatingMode(mode) {
  if (!["interactive", "autopilot"].includes(mode)) return;
  operatingMode = mode;
  document.querySelectorAll("[data-operating-mode]").forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.operatingMode === mode));
  });
  const locked = mode === "autopilot";
  elements.allowAllButton.disabled = locked;
  elements.allowAllButton.title = locked
    ? "Allow All is locked while Autopilot is active"
    : "Automatically approve actions across the whole server";
}

function updateReasoningEffort(effort) {
  const choices = ["default", "off", "low", "medium", "high"];
  if (!choices.includes(effort)) return;
  reasoningEffort = effort;
  const label = effort === "default"
    ? "Default"
    : effort[0].toUpperCase() + effort.slice(1);
  elements.reasoningEffortButton.textContent = `Effort: ${label}`;
  elements.reasoningEffortButton.setAttribute("aria-label", `Reasoning Effort: ${label}`);
  for (const choice of elements.reasoningEffortOptions.querySelectorAll("[data-reasoning-effort]")) {
    choice.setAttribute("aria-pressed", String(choice.dataset.reasoningEffort === effort));
  }
}

function closeComposerMenu() {
  elements.composerMenu.hidden = true;
  elements.composerMenuToggle.setAttribute("aria-expanded", "false");
  elements.reasoningEffortOptions.hidden = true;
  elements.reasoningEffortButton.setAttribute("aria-expanded", "false");
}

elements.composerMenuToggle.addEventListener("click", () => {
  elements.composerMenu.hidden = !elements.composerMenu.hidden;
  elements.composerMenuToggle.setAttribute("aria-expanded", String(!elements.composerMenu.hidden));
});
document.addEventListener("click", (event) => {
  if (!event.target.closest?.(".composer-menu")) closeComposerMenu();
});
document.querySelectorAll("[data-operating-mode]").forEach((button) => {
  button.addEventListener("click", async () => {
    const mode = button.dataset.operatingMode;
    if (!activeChatId) {
      if (mode === "autopilot") {
        if (allowAllBeforeStartMode === null) allowAllBeforeStartMode = allowAll;
        updateAllowAll(true);
      } else if (allowAllBeforeStartMode !== null) {
        updateAllowAll(allowAllBeforeStartMode);
        allowAllBeforeStartMode = null;
      }
      updateOperatingMode(mode);
      closeComposerMenu();
      return;
    }
    button.disabled = true;
    try {
      const result = await api("/api/chats", {
        action: "set_mode",
        chat_id: activeChatId,
        operating_mode: mode,
      });
      updateOperatingMode(result.operating_mode);
      updateAllowAll(Boolean(result.allow_all));
      closeComposerMenu();
    } catch (error) {
      setStatus(elements.connectionStatus, error.message);
    } finally {
      button.disabled = false;
    }
  });
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !elements.composerMenu.hidden) {
    closeComposerMenu();
    elements.composerMenuToggle.focus();
    return;
  }
  if (commandPending && !event.target.matches("input, textarea, [contenteditable='true']")) {
    if (event.altKey && event.key === "Enter") {
      event.preventDefault();
      void respondToCommand(true);
    } else if (event.key === "Escape") {
      event.preventDefault();
      void respondToCommand(false);
    }
  }
});
elements.allowAllButton.addEventListener("click", async () => {
  const enabled = !allowAll;
  elements.allowAllButton.disabled = true;
  try {
    const result = await api("/api/allow-all", { allow_all: enabled });
    updateAllowAll(result.allow_all);
    if (result.running && activeChatId) {
      commandPending = false;
      elements.commandControls.hidden = true;
      setBusy(true);
      void pollSession(activeChatId);
    }
  } catch (error) {
    updateAllowAll(allowAll);
    setStatus(elements.connectionStatus, error.message);
  } finally {
    elements.allowAllButton.disabled = false;
  }
});
elements.reasoningEffortButton.addEventListener("click", () => {
  const opening = elements.reasoningEffortOptions.hidden;
  elements.reasoningEffortOptions.hidden = !opening;
  elements.reasoningEffortButton.setAttribute("aria-expanded", String(opening));
});
for (const choice of elements.reasoningEffortOptions.querySelectorAll("[data-reasoning-effort]")) {
  choice.addEventListener("click", async () => {
    const effort = choice.dataset.reasoningEffort;
    elements.reasoningEffortButton.disabled = true;
    try {
      const result = await api("/api/reasoning-effort", { reasoning_effort: effort });
      updateReasoningEffort(result.reasoning_effort);
      elements.reasoningEffortOptions.hidden = true;
      elements.reasoningEffortButton.setAttribute("aria-expanded", "false");
    } catch (error) {
      setStatus(elements.connectionStatus, error.message);
    } finally {
      elements.reasoningEffortButton.disabled = false;
    }
  });
}
setInterval(async () => {
  if (
    !authenticated
    || !configured
    || !activeChatId
    || elements.allowAllButton.disabled
    || elements.reasoningEffortButton.disabled
  ) return;
  try {
    const [allowResult, effortResult] = await Promise.all([
      api("/api/allow-all"),
      api("/api/reasoning-effort"),
    ]);
    if (elements.allowAllButton.disabled || elements.reasoningEffortButton.disabled) return;
    const changed = allowAll !== allowResult.allow_all;
    updateAllowAll(allowResult.allow_all);
    updateReasoningEffort(effortResult.reasoning_effort);
    if (changed && allowAll && commandPending) {
      commandPending = false;
      elements.commandControls.hidden = true;
      setBusy(true);
      void pollSession(activeChatId);
    }
  } catch (error) {
    setStatus(elements.connectionStatus, `Could not refresh composer settings: ${error.message}`);
  }
}, 3000);
elements.addFileButton.addEventListener("click", () => {
  closeComposerMenu();
  elements.chatFiles.click();
});
elements.chatFiles.addEventListener("change", updateChatFileSelection);
elements.clearChatFiles.addEventListener("click", clearChatFileSelection);

function selectSettingsTab(name) {
  for (const button of elements.settingsTabs.querySelectorAll("[data-tab]")) {
    const active = button.dataset.tab === name;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", String(active));
  }
  for (const panel of elements.settingsPanel.querySelectorAll("[data-settings-panel]")) {
    panel.hidden = panel.dataset.settingsPanel !== name;
  }
  if (name === "shell-sessions") {
    void refreshShellSessions();
  }
  if (name === "patches") {
    void refreshPatches();
  }
  if (name === "subagents") {
    void refreshSubagents();
  }
}

setInterval(() => {
  const subagentsPanel = elements.settingsPanel?.querySelector('[data-settings-panel="subagents"]');
  if (subagentsPanel && !subagentsPanel.hidden) {
    void refreshSubagents();
  }
}, 3000);

function syncSettingsTheme() {
  document.body.classList.toggle("theme-settings", !elements.settingsPanel.hidden);
}

function setModelUsageSetting(modelUsage, model, key, value) {
  const settings = modelUsage[model] ?? {};
  if (!settings || typeof settings !== "object" || Array.isArray(settings)) {
    throw new Error(`Model usage settings for ${model} must be a JSON object.`);
  }
  const next = { ...settings };
  if (value === null) {
    delete next[key];
    if (Object.keys(next).length) modelUsage[model] = next;
    else delete modelUsage[model];
  } else {
    next[key] = value;
    modelUsage[model] = next;
  }
}

function updateModelTemperature(modelUsage, model, inputValue, inputNumber) {
  const temperature = inputValue === "" ? null : inputNumber;
  if (temperature !== null
      && (!Number.isFinite(temperature) || temperature < 0 || temperature > 2)) {
    throw new Error(`Temperature for ${model} must be between 0.0 and 2.0.`);
  }
  setModelUsageSetting(modelUsage, model, "temperature", temperature);
}

function updateModelCompactionThreshold(modelUsage, model, inputValue, inputNumber) {
  const threshold = inputValue === "" ? null : inputNumber;
  if (threshold !== null
      && (!Number.isSafeInteger(threshold) || threshold < 0)) {
    throw new Error(`Compaction threshold for ${model} must be a non-negative integer.`);
  }
  setModelUsageSetting(modelUsage, model, "context_compaction_threshold", threshold);
}

function syncModelUsageSetting(model, input, update, errorLabel) {
  try {
    const modelUsage = JSON.parse(elements.modelUsage.value || "{}");
    if (!modelUsage || typeof modelUsage !== "object" || Array.isArray(modelUsage)) {
      throw new Error("Model usage settings must be a JSON object.");
    }
    update(modelUsage, model, input.value, input.valueAsNumber);
    settingsModelUsage = modelUsage;
    elements.modelUsage.value = JSON.stringify(modelUsage, null, 2);
    setStatus(elements.settingsStatus, "");
  } catch (error) {
    setStatus(elements.settingsStatus, `${errorLabel}: ${error.message}`);
  }
}

function syncModelTemperature(model, input) {
  syncModelUsageSetting(model, input, updateModelTemperature, "Temperature");
}

function syncModelCompactionThreshold(model, input) {
  syncModelUsageSetting(
    model,
    input,
    updateModelCompactionThreshold,
    "Compaction threshold",
  );
}

function renderSavedModels() {
  elements.savedModelsList.replaceChildren();
  for (const model of settingsModelIds) {
    const row = document.createElement("div");
    row.className = "saved-model-row";
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "default-model";
    radio.value = model;
    radio.checked = model === settingsDefaultModel;
    radio.setAttribute("aria-label", `Set ${model} as default`);
    radio.addEventListener("change", () => {
      settingsDefaultModel = model;
      renderSavedModels();
    });
    const name = document.createElement("span");
    name.className = "model-name";
    name.textContent = model;
    name.title = model;
    row.append(radio, name);
    const temperatureLabel = document.createElement("label");
    temperatureLabel.className = "saved-model-temperature";
    temperatureLabel.title = `Temperature for ${model}; leave blank to use the model default.`;
    const temperatureText = document.createElement("span");
    temperatureText.textContent = "Temp";
    const temperature = document.createElement("input");
    temperature.type = "number";
    temperature.min = "0";
    temperature.max = "2";
    temperature.step = "0.1";
    temperature.placeholder = "Default";
    temperature.value = settingsModelUsage[model]?.temperature == null
      ? ""
      : String(settingsModelUsage[model].temperature);
    temperature.dataset.modelTemperature = model;
    temperature.setAttribute("aria-label", `Temperature for ${model}`);
    temperature.addEventListener("change", () => syncModelTemperature(model, temperature));
    temperatureLabel.append(temperatureText, temperature);
    row.append(temperatureLabel);
    const compactionLabel = document.createElement("label");
    compactionLabel.className = "saved-model-temperature";
    compactionLabel.title = `Compaction threshold for ${model}; leave blank to use the model context limit or the 30,000-token default.`;
    const compactionText = document.createElement("span");
    compactionText.textContent = "Compact";
    const compaction = document.createElement("input");
    compaction.type = "number";
    compaction.min = "0";
    compaction.step = "1";
    compaction.placeholder = "Default";
    compaction.value = settingsModelUsage[model]?.context_compaction_threshold == null
      ? ""
      : String(settingsModelUsage[model].context_compaction_threshold);
    compaction.dataset.modelCompactionThreshold = model;
    compaction.setAttribute("aria-label", `Compaction threshold for ${model}`);
    compaction.addEventListener("change", () => syncModelCompactionThreshold(model, compaction));
    compactionLabel.append(compactionText, compaction);
    row.append(compactionLabel);
    if (model === settingsDefaultModel) {
      const badge = document.createElement("small");
      badge.textContent = "Default";
      row.append(badge);
    }
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "quiet-button danger-button";
    remove.dataset.removeModel = model;
    remove.textContent = "Remove";
    remove.disabled = settingsModelIds.length <= 1;
    remove.setAttribute("aria-label", `Remove ${model}`);
    row.append(remove);
    elements.savedModelsList.append(row);
  }
  const selectedFastModel = elements.fastModel.value;
  elements.fastModel.replaceChildren();
  const sameAsChat = document.createElement("option");
  sameAsChat.value = "";
  sameAsChat.textContent = "Same as chat model";
  elements.fastModel.append(sameAsChat);
  for (const model of settingsModelIds) {
    const option = document.createElement("option");
    option.value = model;
    option.textContent = model;
    elements.fastModel.append(option);
  }
  elements.fastModel.value = settingsModelIds.includes(selectedFastModel)
    ? selectedFastModel
    : "";
  const selectedBrainModel = elements.brainModel.value;
  elements.brainModel.replaceChildren();
  const disabledBrainModel = document.createElement("option");
  disabledBrainModel.value = "";
  disabledBrainModel.textContent = "Disabled";
  elements.brainModel.append(disabledBrainModel);
  for (const model of settingsModelIds) {
    const option = document.createElement("option");
    option.value = model;
    option.textContent = model;
    elements.brainModel.append(option);
  }
  elements.brainModel.value = settingsModelIds.includes(selectedBrainModel)
    ? selectedBrainModel
    : "";
}

function renderChatModelMenu(activeModel) {
  elements.modelMenu.replaceChildren();
  for (const model of configuredModels) {
    const item = document.createElement("button");
    item.type = "button";
    item.role = "menuitemradio";
    item.dataset.modelId = model;
    item.setAttribute("aria-checked", String(model === activeModel));
    const name = document.createElement("span");
    name.textContent = model;
    item.append(name);
    if (model === activeModel) {
      const selected = document.createElement("small");
      selected.textContent = "Current";
      item.append(selected);
    }
    elements.modelMenu.append(item);
  }
}

function setActiveChatModel(model) {
  activeChatModel = model || settingsDefaultModel || "";
  elements.modelPill.textContent = activeChatModel;
  elements.modelPill.setAttribute("aria-label", `Active model: ${activeChatModel}`);
  elements.modelPill.disabled = readOnlyChat || chatBusy || configuredModels.length < 2;
  renderChatModelMenu(activeChatModel);
}

function closeModelMenu() {
  elements.modelMenu.hidden = true;
  elements.modelPill.setAttribute("aria-expanded", "false");
}

async function chooseChatModel(model) {
  if (!configuredModels.includes(model) || chatBusy) return;
  const chatId = activeChatId;
  if (model === activeChatModel) {
    closeModelMenu();
    return;
  }
  try {
    const result = chatId
      ? await api("/api/chats", {
        action: "set_model",
        chat_id: chatId,
        model,
      })
      : await api("/api/settings", {
        model,
        models: configuredModels,
      });
    if (activeChatId !== chatId) return;
    modelSelectionRevision += 1;
    if (chatId) {
      updateChatUsage(result.usage, result.telemetry);
    } else {
      settingsDefaultModel = result.model || model;
      elements.statusLine.textContent = `${result.name || "LOA"} | ${settingsDefaultModel}`;
    }
    setActiveChatModel(result.model || model);
    closeModelMenu();
    setStatus(chatId ? elements.connectionStatus : elements.homeStatus, "");
  } catch (error) {
    setStatus(chatId ? elements.connectionStatus : elements.homeStatus, error.message);
  }
}

function syncPolledModel(model, observedRevision) {
  if (
    observedRevision !== modelSelectionRevision
    || !model
    || model === activeChatModel
  ) return;
  setActiveChatModel(model);
}

function showSettings(config, isSetup, openPanel = true) {
  setStatus(elements.homeStatus, "");
  elements.workspaceSidebar.hidden = !configured;
  configuredModels = Array.isArray(config.models) && config.models.length
    ? [...new Set(config.models)]
    : [config.model];
  if (!configuredModels.includes(config.model)) configuredModels.unshift(config.model);
  settingsModelIds = [...configuredModels];
  settingsDefaultModel = config.model;
  if (!activeChatId) setActiveChatModel(config.model);
  else renderChatModelMenu(activeChatModel);
  if (typeof config.default_ollama_host === "string") {
    defaultOllamaHost = config.default_ollama_host;
  }
  if (openPanel) {
    elements.settingsPanel.hidden = false;
    elements.projectsPanel.hidden = true;
    elements.homePanel.hidden = true;
    elements.chatsPanel.hidden = true;
    elements.chatPanel.hidden = true;
  }
  elements.settingsHeading.textContent = isSetup ? "Set up your assistant" : "Assistant settings";
  elements.settingsClose.hidden = isSetup;
  elements.reasoningEffort.value =
    config.default_reasoning_effort || config.reasoning_effort || "default";
  elements.fastReasoningEffort.value = config.fast_reasoning_effort || "off";
  elements.ollamaHost.value = config.ollama_host || defaultOllamaHost;
  elements.modelUsage.value = JSON.stringify(config.model_usage || {}, null, 2);
  settingsModelUsage = JSON.parse(elements.modelUsage.value);
  renderSavedModels();
  elements.fastModel.value = config.fast_model || "";
  elements.brainModel.value = config.brain_model || "";
  elements.mcpLazyLoading.checked = config.mcp_lazy_loading !== false;
  elements.mcpIncludeDescriptions.checked = config.mcp_include_descriptions === true;
  elements.menuIcons.checked = config.menu_icons === true;
  elements.fencedCodeCommands.checked = Boolean(config.fenced_code_commands);
  elements.maxAutopilotTurns.value = String(config.max_autopilot_turns || 100);
  elements.subagentsEnabled.checked = config.subagents_enabled !== false;
  setAlwaysMenuIcons(elements.menuIcons.checked);
  elements.ollamaHost.placeholder = defaultOllamaHost;
  const imageGen = config.image_gen || {};
  elements.imageGenEnabled.checked = imageGen.enabled !== false;
  elements.imageGenProvider.value = imageGen.provider || "openai";
  elements.imageGenModel.value = imageGen.model || "gpt-image-1";
  elements.imageGenApiKey.value = "";
  elements.imageGenApiKey.disabled = false;
  elements.imageGenKeyStatus.textContent = imageGen.api_key_configured
    ? "An API key is configured. Leave blank to keep it."
    : "No saved API key. You can also use OPENAI_API_KEY or GEMINI_API_KEY.";
  elements.imageGenClearKey.checked = false;
  elements.imageGenSize.value = imageGen.size || "1024x1024";
  elements.imageGenQuality.value = imageGen.quality || "high";
  setStatus(elements.imageGenStatus, "");
  const profile = config.profile || {};
  elements.profileName.value = profile.name || "";
  elements.homeProfileName.textContent = profile.name?.trim() || "Local User";
  elements.homeProfileModel.textContent = config.model || "No model selected";
  elements.profilePreferences.value = profile.preferences || "";
  elements.profileHardware.value = profile.hardware || "";
  elements.profileRoutines.value = profile.routines || "";
  elements.profileGoals.value = profile.goals || "";
  elements.profileNotes.value = profile.notes || "";
  currentChatProjectId = config.current_chat_project_id || null;
  renderProjects(
    config.projects || [],
    currentChatProjectId || "",
  );
  renderBrainEntries(config.brain_entries || []);
  renderCronJobs(config.cron_jobs || []);
  selectSettingsTab("general");
  elements.mcpServers.value = JSON.stringify(config.mcp_servers || [], null, 2);
  currentSkillStates = { ...(config.skill_states || {}) };
  renderMcpControls();
  renderSkillControls(config.skills || []);
  if (isSetup) {
    elements.settingsPanel.hidden = false;
    elements.projectsPanel.hidden = true;
    elements.homePanel.hidden = true;
    elements.chatPanel.hidden = true;
    elements.settingsToggle.hidden = true;
    elements.chatForm.hidden = true;
    elements.logoutButton.hidden = true;
  }
  syncSettingsTheme();
}

function relativeChatTime(timestamp) {
  const updatedAt = Date.parse(timestamp);
  if (!Number.isFinite(updatedAt)) {
    return timestamp.slice(0, 10);
  }
  const seconds = Math.max(0, Math.floor((Date.now() - updatedAt) / 1000));
  const units = [
    ["year", 31536000],
    ["month", 2592000],
    ["week", 604800],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  const formatter = new Intl.RelativeTimeFormat("en-US", { numeric: "auto" });
  for (const [unit, duration] of units) {
    if (seconds >= duration) {
      return formatter.format(-Math.floor(seconds / duration), unit);
    }
  }
  return "just now";
}

function moveComposerTo(container) {
  container.append(elements.chatForm);
  elements.messageInput.placeholder = container === elements.homeComposer
    ? "How can I help you today?"
    : "Ask LOA...";
}

function renderSidebarProjects() {
  elements.homeProjectList.replaceChildren();
  if (!projectEntries.length) {
    const empty = document.createElement("p");
    empty.className = "sidebar-project-empty";
    empty.textContent = "No projects yet.";
    elements.homeProjectList.append(empty);
    return;
  }
  for (const project of projectEntries) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "sidebar-project-choice";
    button.dataset.sidebarProjectId = project.id;
    button.setAttribute("aria-current", String(project.id === activeWorkspaceProjectId));
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", menuIcons["home-projects"]);
    icon.append(path);
    const title = document.createElement("span");
    title.className = "sidebar-project-title";
    title.textContent = project.name;
    button.append(icon, title);
    elements.homeProjectList.append(button);
  }
}

async function refreshHomeChats(preserveActiveChat = false) {
  const currentActiveChatId = activeChatId;
  const chatsPath = hiddenChatsMode ? "/api/chats?hidden=1" : "/api/chats";
  elements.sidebarHiddenBanner.hidden = !hiddenChatsMode;
  const result = await apiWithBusyRetry(chatsPath);
  pinConfigured = Boolean(result.pin_configured);
  setStatus(elements.homeStatus, "");
  savedChatEntries = result.chats || [];
  activeChatId = preserveActiveChat ? currentActiveChatId : result.active_chat_id;
  const activeChat = savedChatEntries.find((chat) => chat.id === activeChatId);
  const activeIsRunning = Boolean(activeChat?.running);
  if (!preserveActiveChat) {
    currentChatProjectId =
      savedChatEntries.find((chat) => chat.id === activeChatId)?.project_id || null;
  }
  const sidebarChats = savedChatEntries.filter((chat) => !chat.project_id);
  elements.homeRecentChats.replaceChildren();
  if (!sidebarChats.length) {
    const empty = document.createElement("p");
    empty.className = "history-empty";
    empty.textContent = hiddenChatsMode ? "No hidden chats." : "No saved conversations yet.";
    elements.homeRecentChats.append(empty);
    return;
  }
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);
  const groups = new Map([["Today", []], ["Yesterday", []], ["Previous", []]]);
  for (const chat of sidebarChats) {
    const updated = new Date(chat.updated_at);
    updated.setHours(0, 0, 0, 0);
    const key = updated.getTime() === today.getTime()
      ? "Today"
      : updated.getTime() === yesterday.getTime()
        ? "Yesterday"
        : "Previous";
    groups.get(key).push(chat);
  }
  for (const [label, chats] of groups) {
    if (!chats.length) continue;
    const group = document.createElement("section");
    group.className = "history-group";
    const heading = document.createElement("h2");
    heading.className = "history-heading";
    heading.textContent = label;
    group.append(heading);
    for (const chat of chats) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "home-chat-choice";
      button.dataset.chatId = chat.id;
      button.setAttribute("aria-current", String(chat.id === activeChatId));
      const title = document.createElement("strong");
      title.className = "history-chat-title";
      title.textContent = chat.title;
      if (chat.id === activeChatId && activeIsRunning) {
        const dot = document.createElement("span");
        dot.className = "history-running-dot";
        dot.setAttribute("aria-label", "Running");
        dot.title = "Running";
        button.append(dot);
      }
      button.append(title);
      group.append(button);
    }
    elements.homeRecentChats.append(group);
  }
  applySidebarSearch();
}

async function showHome() {
  setStatus(elements.homeStatus, "");
  if (hiddenChatsMode || activeChatId) {
    try {
      await api("/api/chats", { action: "home" });
    } catch (error) {
      setStatus(elements.connectionStatus, error.message);
      return;
    }
  }
  hiddenChatsMode = false;
  archivedChatsMode = false;
  document.body.classList.remove("theme-hidden", "theme-archived");
  elements.sidebarHiddenBanner.hidden = true;
  readOnlyChat = false;
  sessionPollGeneration += 1;
  activeChatId = null;
  if (allowAllBeforeStartMode !== null) {
    updateAllowAll(allowAllBeforeStartMode);
    allowAllBeforeStartMode = null;
  }
  updateOperatingMode("interactive");
  closeModelMenu();
  setActiveChatModel(settingsDefaultModel);
  currentChatProjectId = null;
  selectedChatId = null;
  elements.messageInput.value = "";
  clearChatFileSelection();
  commandPending = false;
  stopRequested = false;
  moveComposerTo(elements.homeComposer);
  elements.messages.replaceChildren();
  elements.workspaceSidebar.hidden = !configured;
  elements.homePanel.hidden = !configured;
  elements.settingsPanel.hidden = true;
  syncSettingsTheme();
  elements.projectsPanel.hidden = true;
  elements.chatsPanel.hidden = true;
  elements.chatPanel.hidden = true;
  elements.chatForm.hidden = !configured;
  elements.commandControls.hidden = true;
  setBusy(false);
  if (configured) {
    try {
      await refreshHomeChats();
      setStatus(elements.homeStatus, "");
    } catch (error) {
      setStatus(elements.homeStatus, error.message);
    }
  }
}

async function refreshProjectData(preferredProjectId = null) {
  const projectResult = await api("/api/projects");
  projectEntries = projectResult.projects || [];
  renderProjects(
    projectEntries,
    preferredProjectId || currentChatProjectId || "",
  );
}

async function showProjectWorkspace(projectId) {
  setStatus(elements.homeStatus, "");
  try {
    await refreshProjectData(projectId);
    const project = projectEntries.find((item) => item.id === projectId);
    if (!project) {
      await showHome();
      return;
    }
    activeWorkspaceProjectId = project.id;
    renderSidebarProjects();
    elements.projectWorkspaceTitle.textContent = project.name;
    elements.projectWorkspaceDescription.textContent =
      project.description || "Project workspace";
    elements.projectWorkspaceDirectory.textContent =
      project.directory || "No directory configured";
    elements.projectWorkspaceEdit.disabled = false;
    elements.projectWorkspaceDelete.disabled = false;
    renderSidebarProjects();
    const [currentChats, archivedChats] = await Promise.all([
      api("/api/chats"),
      api("/api/chats?archived=1"),
    ]);
    renderProjectThreads(project.id, [
      ...(currentChats.chats || []),
      ...(archivedChats.chats || []),
    ]);
    elements.workspaceSidebar.hidden = !configured;
    elements.homePanel.hidden = true;
    elements.settingsPanel.hidden = true;
    syncSettingsTheme();
    elements.chatsPanel.hidden = true;
    elements.chatPanel.hidden = true;
    elements.projectsPanel.hidden = false;
    elements.chatForm.hidden = !configured;
    readOnlyChat = false;
    document.querySelector(".attachment-list").hidden = false;
    elements.chatControls.hidden = false;
    moveComposerTo(elements.projectComposer);
    setStatus(elements.projectWorkspaceStatus, "");
  } catch (error) {
    setStatus(elements.projectWorkspaceStatus, error.message);
  }
}

function renderProjectThreads(projectId, chats) {
  elements.projectChatList.replaceChildren();
  const projectChats = chats
    .filter((chat) => chat.project_id === projectId)
    .sort((left, right) => Date.parse(right.updated_at) - Date.parse(left.updated_at));
  if (!projectChats.length) {
    const empty = document.createElement("p");
    empty.className = "project-thread-empty";
    empty.textContent = "No chats in this project yet.";
    elements.projectChatList.append(empty);
    return;
  }
  for (const chat of projectChats) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "project-thread-row";
    row.dataset.projectChatId = chat.id;
    const title = document.createElement("span");
    title.className = "project-thread-title";
    title.textContent = chat.title;
    const time = document.createElement("time");
    time.dateTime = chat.updated_at;
    time.textContent = `${relativeChatTime(chat.updated_at)}${chat.archived ? " · Archived" : ""}`;
    row.append(title, time);
    elements.projectChatList.append(row);
  }
}

function openProjectDialog(project = null) {
  editingProjectId = project?.id || null;
  elements.projectDialogHeading.textContent = project ? "Edit project" : "Create project";
  elements.projectDialogSave.textContent = project ? "Save changes" : "Create project";
  elements.projectDialogName.value = project?.name || "";
  elements.projectDialogDirectory.value = project?.directory || "";
  elements.projectDialogDescription.value = project?.description || "";
  setStatus(elements.projectDialogStatus, "");
  elements.projectDialog.showModal();
  elements.projectDialogName.focus();
}

async function showProjects() {
  try {
    if (!projectEntries.length) await refreshProjectData();
    if (projectEntries[0]) {
      await showProjectWorkspace(projectEntries[0].id);
      return;
    }
    openProjectDialog();
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
  }
}

async function openArchivedChats() {
  setStatus(elements.homeStatus, "");
  elements.archivedChatsSearch.value = "";
  elements.archivedChatsList.replaceChildren();
  setStatus(elements.archivedChatsStatus, "");
  elements.archivedChatsDialog.showModal();
  try {
    const result = await api("/api/chats?archived=1");
    renderArchivedChats(result.chats || []);
  } catch (error) {
    setStatus(elements.archivedChatsStatus, error.message);
  }
}

function renderArchivedChats(chats) {
  elements.archivedChatsList.replaceChildren();
  if (!chats.length) {
    const empty = document.createElement("p");
    empty.className = "archived-chats-empty";
    empty.textContent = "No archived chats.";
    elements.archivedChatsList.append(empty);
    return;
  }
  for (const chat of chats) {
    const row = document.createElement("article");
    row.className = "archived-chat-row";
    row.dataset.archivedChatId = chat.id;
    const details = document.createElement("div");
    details.className = "archived-chat-details";
    const title = document.createElement("strong");
    title.textContent = chat.title;
    const date = document.createElement("span");
    const updatedAt = Date.parse(chat.updated_at);
    date.textContent = Number.isFinite(updatedAt)
      ? new Intl.DateTimeFormat("en-US", { dateStyle: "medium" }).format(updatedAt)
      : chat.updated_at.slice(0, 10);
    const count = document.createElement("span");
    count.textContent = `${chat.message_count} messages`;
    details.append(title, date, count);
    const actions = document.createElement("div");
    actions.className = "archived-chat-actions";
    for (const [action, label] of [
      ["view", "View"],
      ["restore", "Restore"],
      ["delete", "Delete"],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = action === "delete" ? "quiet-button danger-button" : "quiet-button";
      button.dataset.archivedAction = action;
      button.textContent = label;
      actions.append(button);
    }
    row.append(details, actions);
    elements.archivedChatsList.append(row);
  }
  filterArchivedChats();
}

function filterArchivedChats() {
  const query = elements.archivedChatsSearch.value.trim().toLocaleLowerCase();
  for (const row of elements.archivedChatsList.querySelectorAll(".archived-chat-row")) {
    row.hidden = query.length > 0 && !row.textContent.toLocaleLowerCase().includes(query);
  }
}

async function refreshProjectWorkspace() {
  if (!activeWorkspaceProjectId) return;
  const [projectResult, currentChats, archivedChats] = await Promise.all([
    api("/api/projects"),
    api("/api/chats"),
    api("/api/chats?archived=1"),
  ]);
  projectEntries = projectResult.projects || [];
  const project = projectEntries.find((item) => item.id === activeWorkspaceProjectId);
  if (project) {
    elements.projectWorkspaceTitle.textContent = project.name;
    elements.projectWorkspaceDescription.textContent = project.description || "Project workspace";
    elements.projectWorkspaceDirectory.textContent = project.directory || "No directory configured";
  }
  renderProjectThreads(activeWorkspaceProjectId, [
    ...(currentChats.chats || []),
    ...(archivedChats.chats || []),
  ]);
}

function renderBrainEntries(entries) {
  elements.brainEntries.replaceChildren();
  if (!entries.length) {
    elements.brainEntries.textContent = "No Brain entries yet.";
    return;
  }
  for (const entry of entries) {
    const row = document.createElement("button");
    row.type = "button";
    row.className = "brain-row";
    row.dataset.brainEntry = entry.id;
    const content = document.createElement("span");
    content.className = "brain-row-content";
    content.textContent = entry.content;
    const meta = document.createElement("span");
    meta.className = "brain-row-meta";
    if (entry.pinned) {
      const pinBadge = document.createElement("span");
      pinBadge.className = "brain-pin-badge";
      pinBadge.textContent = "Pinned";
      meta.append(pinBadge);
    }
    const category = document.createElement("span");
    category.className = "brain-category-badge";
    category.textContent = entry.category;
    const project = document.createElement("span");
    project.className = "brain-project-pill";
    project.textContent = entry.project_id
      ? projectEntries.find((item) => item.id === entry.project_id)?.name || "Project"
      : "Global";
    meta.append(category, project);
    row.append(content, meta);
    elements.brainEntries.append(row);
  }
}

function renderBrainProjectOptions(select, preferredProjectId = null) {
  const selectedProjectId = select.value;
  select.replaceChildren();
  const global = document.createElement("option");
  global.value = "";
  global.textContent = "Global (all chats)";
  select.append(global);
  for (const project of projectEntries) {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = project.name;
    select.append(option);
  }
  const candidate = preferredProjectId !== null
    ? preferredProjectId
    : selectedProjectId;
  select.value = projectEntries.some((project) => project.id === candidate)
    ? candidate
    : "";
}

function renderBrainProjectFilter() {
  const selectedProjectId = elements.brainProjectFilter.value || "__all__";
  elements.brainProjectFilter.replaceChildren();
  for (const [value, label] of [
    ["__all__", "All memories"],
    ["__global__", "Global only"],
  ]) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    elements.brainProjectFilter.append(option);
  }
  for (const project of projectEntries) {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = project.name;
    elements.brainProjectFilter.append(option);
  }
  elements.brainProjectFilter.value = selectedProjectId;
  if (!elements.brainProjectFilter.value) elements.brainProjectFilter.value = "__all__";
}

async function loadBrainEntries() {
  const parameters = new URLSearchParams({
    q: elements.brainSearch.value,
    project_id: elements.brainProjectFilter.value || "__all__",
  });
  const result = await api(`/api/brain?${parameters.toString()}`);
  renderBrainEntries(result.entries || []);
}

async function openBrainEntry(entryId) {
  const result = await api(`/api/brain?id=${encodeURIComponent(entryId)}`);
  const { entry, links } = result;
  activeBrainEntryId = entry.id;
  elements.brainEntryContent.value = entry.content;
  const standardCategories = ["fact", "preference", "routine", "goal", "project", "note"];
  for (const option of [...elements.brainEntryCategory.options]) {
    if (!standardCategories.includes(option.value)) option.remove();
  }
  if (!standardCategories.includes(entry.category)) {
    const customCategory = document.createElement("option");
    customCategory.value = entry.category;
    customCategory.textContent = entry.category;
    elements.brainEntryCategory.append(customCategory);
  }
  elements.brainEntryCategory.value = entry.category;
  renderBrainProjectOptions(elements.brainEntryProject, entry.project_id || "");
  elements.brainEntryId.textContent = entry.id;
  elements.brainEntryCreated.textContent = entry.created_at;
  elements.brainEntrySourceLabel.hidden = !entry.source;
  elements.brainEntrySource.hidden = !entry.source;
  elements.brainEntrySource.textContent = entry.source || "";
  elements.brainEntrySourceType.textContent = entry.source_type || "Legacy";
  elements.brainEntryChatLabel.hidden = !entry.source_chat_id;
  elements.brainEntryChatId.hidden = !entry.source_chat_id;
  elements.brainEntryChatId.textContent = entry.source_chat_id || "";
  const hasMetadata = entry.source_metadata
    && Object.keys(entry.source_metadata).length > 0;
  elements.brainEntryMetadataLabel.hidden = !hasMetadata;
  elements.brainEntryMetadata.parentElement.hidden = !hasMetadata;
  elements.brainEntryMetadata.textContent = hasMetadata
    ? JSON.stringify(entry.source_metadata, null, 2)
    : "";
  elements.brainEntryTokens.textContent = JSON.stringify(entry.tokens || [], null, 2);
  elements.brainEntryRelated.replaceChildren();
  if (!links.length) {
    const empty = document.createElement("li");
    empty.textContent = "No related memories.";
    elements.brainEntryRelated.append(empty);
  } else {
    for (const link of links) {
      const item = document.createElement("li");
      const terms = link.link_metadata?.shared_terms || [];
      item.textContent = `${link.relationship}: ${link.entry.content}`
        + (terms.length ? ` (shared terms: ${terms.join(", ")})` : "");
      elements.brainEntryRelated.append(item);
    }
  }
  setStatus(elements.brainEntryStatus, "");
  elements.brainEntryDialog.showModal();
  elements.brainEntryContent.focus();
}

function renderProjects(projects, preferredProjectId = null) {
  projectEntries = Array.isArray(projects) ? projects : [];
  const selectedProjectId = elements.projectSelection.value;
  elements.projectSelection.replaceChildren();
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "No project";
  elements.projectSelection.append(none);
  for (const project of projectEntries) {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = project.name;
    elements.projectSelection.append(option);
  }
  const selectedProject = preferredProjectId !== null
    ? preferredProjectId
    : selectedProjectId || currentChatProjectId || "";
  elements.projectSelection.value = projectEntries.some(
    (project) => project.id === selectedProject,
  ) ? selectedProject : "";
  const project = projectEntries.find(
    (item) => item.id === elements.projectSelection.value,
  );
  elements.projectName.value = project?.name || "";
  elements.projectDirectory.value = project?.directory || "";
  elements.projectDescription.value = project?.description || "";
  renderBrainProjectOptions(elements.brainAddProject, currentChatProjectId || "");
  renderBrainProjectOptions(elements.brainEntryProject);
  renderBrainProjectFilter();
  elements.projectAssignChat.disabled = !activeChatId || readOnlyChat;
  elements.projectUpdate.disabled = !elements.projectSelection.value;
  elements.projectDelete.disabled = !elements.projectSelection.value;
  renderSidebarProjects();
}

let latestSubagentsSnapshot = "";
let subagentRefreshInFlight = false;
let subagentRefreshPending = false;
let subagentActionInFlight = null;

function subagentStatusClass(status) {
  return `subagent-status subagent-status-${String(status || "unknown").replace(/[^a-z0-9_-]/gi, "-")}`;
}

function renderSubagentCard(card, subagent) {
  if (!subagent || typeof subagent !== "object") return;
  const status = card.querySelector(".subagent-status");
  const title = card.querySelector(".subagent-card-header strong");
  const task = card.querySelector(".subagent-task");
  if (title) title.textContent = subagent.name || "Subagent";
  if (status) {
    status.className = subagentStatusClass(subagent.status);
    status.textContent = subagent.status || "unknown";
  }
  if (task) task.textContent = subagent.task || "";

  let approval = card.querySelector(".subagent-approval");
  const needsApproval = subagent.status === "blocked" && subagent.action;
  if (needsApproval) {
    const actionText = JSON.stringify(subagent.action, null, 2);
    if (!approval) {
      approval = document.createElement("details");
      approval.className = "subagent-details subagent-approval";
      approval.open = true;
      const summary = document.createElement("summary");
      summary.textContent = "Command approval required";
      const output = document.createElement("pre");
      const actions = document.createElement("div");
      actions.className = "subagent-actions";
      const approve = document.createElement("button");
      approve.type = "button";
      approve.className = "primary-button";
      approve.textContent = "Approve";
      const reject = document.createElement("button");
      reject.type = "button";
      reject.className = "quiet-button danger-button";
      reject.textContent = "Reject";
      const respond = async (approved) => {
        if (subagentActionInFlight) return;
        const id = card.dataset.subagentId;
        subagentActionInFlight = id;
        approve.disabled = true;
        reject.disabled = true;
        try {
          await api("/api/subagents", {
            operation: approved ? "approve" : "reject",
            subagent_id: id,
          });
          await refreshSubagents(true);
        } catch (error) {
          status.textContent = `${approved ? "approval" : "rejection"} failed: ${error.message}`;
          approve.disabled = false;
          reject.disabled = false;
        } finally {
          subagentActionInFlight = null;
        }
      };
      approve.addEventListener("click", () => { void respond(true); });
      reject.addEventListener("click", () => { void respond(false); });
      actions.append(approve, reject);
      approval.append(summary, output, actions);
      card.append(approval);
    }
    const output = approval.querySelector("pre");
    updateScrollableText(output, actionText);
    const busy = subagentActionInFlight === subagent.id;
    for (const button of approval.querySelectorAll("button")) {
      button.disabled = busy;
    }
  } else if (approval) {
    approval.remove();
  }

  let resultDetails = card.querySelector(".subagent-result");
  if (subagent.result) {
    if (!resultDetails) {
      resultDetails = document.createElement("details");
      resultDetails.className = "subagent-details subagent-result";
      const summary = document.createElement("summary");
      summary.textContent = "Final answer";
      const output = document.createElement("pre");
      resultDetails.append(summary, output);
      card.append(resultDetails);
    }
    updateScrollableText(resultDetails.querySelector("pre"), subagent.result);
  } else if (resultDetails) {
    resultDetails.remove();
  }

  let callsDetails = card.querySelector(".subagent-loa-calls");
  const loaCalls = Array.isArray(subagent.loa_calls) ? subagent.loa_calls : [];
  if (loaCalls.length) {
    const callsText = loaCalls.map((call) =>
      `Question:\n${call.question || ""}\n\nResult:\n${call.result || ""}`
    ).join("\n\n---\n\n");
    if (!callsDetails) {
      callsDetails = document.createElement("details");
      callsDetails.className = "subagent-details subagent-loa-calls";
      const summary = document.createElement("summary");
      const output = document.createElement("pre");
      callsDetails.append(summary, output);
      card.append(callsDetails);
    }
    callsDetails.querySelector("summary").textContent = `LOA calls (${loaCalls.length})`;
    updateScrollableText(callsDetails.querySelector("pre"), callsText);
  } else if (callsDetails) {
    callsDetails.remove();
  }
}

function createSubagentCard(subagent) {
  const card = document.createElement("article");
  card.className = "subagent-card";
  card.dataset.subagentId = subagent?.id || "";
  const header = document.createElement("div");
  header.className = "subagent-card-header";
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  icon.classList.add("subagent-icon");
  const iconPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  iconPath.setAttribute("d", tabIcons.subagents);
  icon.append(iconPath);
  const title = document.createElement("strong");
  const status = document.createElement("span");
  status.className = "subagent-status";
  header.append(icon, title, status);
  const task = document.createElement("p");
  task.className = "subagent-task";
  card.append(header, task);
  renderSubagentCard(card, subagent);
  return card;
}

async function refreshSubagents(force = false) {
  if (!elements.subagentsList) return;
  const panel = elements.settingsPanel?.querySelector('[data-settings-panel="subagents"]');
  if (!force && (!panel || panel.hidden || elements.settingsPanel.hidden)) return;
  if (subagentRefreshInFlight) {
    subagentRefreshPending = true;
    return;
  }
  subagentRefreshInFlight = true;
  try {
    do {
      subagentRefreshPending = false;
      try {
        const report = await api("/api/subagents");
        elements.subagentsEnabled.checked = report.enabled !== false;
        const subagents = Array.isArray(report.subagents) ? report.subagents : [];
        const snapshot = JSON.stringify(subagents);
        if (!force && snapshot === latestSubagentsSnapshot) {
          continue;
        }

        latestSubagentsSnapshot = snapshot;
        const list = elements.subagentsList;
        const top = list.scrollTop;
        const atBottom = list.scrollHeight - top - list.clientHeight <= 2;
        if (!subagents.length) {
          list.replaceChildren();
          const empty = document.createElement("p");
          empty.className = "status";
          empty.textContent = "No subagents.";
          list.append(empty);
          continue;
        }
        if (list.querySelector(".status") && !list.querySelector(".subagent-card")) {
          list.replaceChildren();
        }
        const existing = new Map([...list.querySelectorAll(".subagent-card")]
          .map((card) => [card.dataset.subagentId, card]));
        for (const subagent of subagents) {
          if (!subagent || typeof subagent !== "object") continue;
          let card = existing.get(subagent.id);
          if (!card) {
            card = createSubagentCard(subagent);
            list.append(card);
          } else {
            renderSubagentCard(card, subagent);
            existing.delete(subagent.id);
          }
        }
        for (const card of existing.values()) card.remove();
        list.scrollTop = atBottom ? list.scrollHeight : top;
      } catch (error) {
        if (subagentActionInFlight) continue;
        elements.subagentsList.replaceChildren();
        latestSubagentsSnapshot = "";
        const empty = document.createElement("p");
        empty.className = "status";
        empty.textContent = `Could not load subagents: ${error.message}`;
        elements.subagentsList.append(empty);
      }
    } while (subagentRefreshPending);
  } finally {
    subagentRefreshInFlight = false;
  }
}

elements.subagentsEnabled.addEventListener("change", async () => {
  const enabled = elements.subagentsEnabled.checked;
  elements.subagentsEnabled.disabled = true;
  setStatus(elements.subagentsEnabledStatus, enabled ? "Enabling..." : "Disabling...");
  try {
    const result = await api("/api/subagents", { enabled });
    elements.subagentsEnabled.checked = result.enabled === true;
    setStatus(
      elements.subagentsEnabledStatus,
      enabled
        ? "Subagents enabled."
        : `Subagents disabled.${result.stopped ? ` Stopped ${result.stopped} active subagent(s).` : ""}`,
    );
    await refreshSubagents(true);
  } catch (error) {
    elements.subagentsEnabled.checked = !enabled;
    setStatus(elements.subagentsEnabledStatus, error.message);
  } finally {
    elements.subagentsEnabled.disabled = false;
  }
});

function renderCronJobs(jobs) {
  elements.cronjobsList.replaceChildren();
  if (!jobs.length) {
    elements.cronjobsList.textContent = "No scheduled jobs.";
    return;
  }
  for (const job of jobs) {
    const row = document.createElement("article");
    row.className = "memory-entry cron-job";
    const details = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = job.name;
    const schedule = document.createElement("small");
    schedule.textContent = `${job.completed ? "Completed" : job.enabled ? "Enabled" : "Disabled"} · ${cronTriggerDescription(job)}`;
    const triggerBadge = document.createElement("span");
    triggerBadge.className = "cron-trigger-badge";
    triggerBadge.textContent = cronTriggerLabel(job.trigger_type);
    const execution = document.createElement("small");
    execution.textContent = `Action: ${job.action_type || "prompt"} · Pre-approved execution: ${
      job.auto_approve ? "Yes (runs automatically without further prompts)" : "No"
    } · Cooldown: ${job.cooldown_seconds ?? 60}s`;
    const oneTimeBadge = document.createElement("span");
    oneTimeBadge.className = "cron-one-time-badge";
    oneTimeBadge.textContent = "One-time";
    const action = document.createElement("p");
    action.textContent = job.payload;
    details.append(name, triggerBadge, schedule, execution);
    if (job.one_time || job.run_once) {
      details.append(oneTimeBadge);
    }
    details.append(action);
    const controls = document.createElement("div");
    controls.className = "cron-actions";
    for (const [label, operation] of [
      [job.enabled ? "Disable" : "Enable", "toggle"],
      ["Edit", "edit"],
      ["Run now", "run"],
      ["Logs", "logs"],
      ["Delete", "delete"],
    ]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = operation === "delete"
        ? "quiet-button always-icon-button"
        : "quiet-button";
      button.textContent = label;
      button.dataset.cronAction = operation;
      button.dataset.jobId = job.id;
      const icon = {
        toggle: "M12 3v9M6 6a8 8 0 1 0 12 0",
        edit: menuIcons["chat-rename"],
        run: "M7 4l12 8-12 8z",
        logs: "M5 4h14v16H5zM8 8h8M8 12h8M8 16h6",
        delete: menuIcons["chat-delete"],
      }[operation];
      addButtonIcon(button, icon, `${label} ${job.name}`);
      if (operation === "run" && job.one_time && job.completed) {
        button.disabled = true;
      }
      controls.append(button);
    }
    row.append(details, controls);
    elements.cronjobsList.append(row);
  }
}

function cronTriggerLabel(type) {
  return ({
    schedule: "Schedule (Cron)",
    folder_new_file: "Folder: New File",
    folder_change: "Folder Changes",
    device_connected: "Device Connected",
    webhook: "Webhook",
  })[type] || "Schedule (Cron)";
}

function cronTriggerDescription(job) {
  const config = job.trigger_config || {};
  switch (job.trigger_type || "schedule") {
    case "folder_new_file":
      return `Folder: New File · ${config.path || "~/Downloads"} · ${config.pattern || "*"}`;
    case "folder_change": {
      const operations = Array.isArray(config.operations)
        ? config.operations.join(", ")
        : "create, modify, delete, rename";
      return `Folder Changes · ${config.path || "~/Downloads"} · ${config.pattern || "*"} · ${operations}`;
    }
    case "device_connected":
      return `Device Connected · Name contains ${config.match || "iPhone"}`;
    case "webhook":
      return `Webhook · Event: ${config.event_name || "custom_event"}`;
    default:
      return `Schedule (Cron) · ${job.schedule || "not specified"}`;
  }
}

function updateCronTriggerFields() {
  const type = elements.cronTriggerType.value;
  elements.cronScheduleField.hidden = type !== "schedule";
  elements.cronTriggerConfig.hidden = type === "schedule";
  for (const section of elements.cronTriggerConfig.querySelectorAll("[data-trigger-config]")) {
    section.hidden = section.dataset.triggerConfig !== type;
  }
}

function currentCronTriggerConfig() {
  switch (elements.cronTriggerType.value) {
    case "folder_change":
      return {
        path: elements.cronFolderPath.value.trim(),
        pattern: elements.cronFolderPattern.value.trim(),
        operations: Array.from(
          elements.cronTriggerConfig.querySelectorAll(
            '[data-trigger-config="folder_change"] input[type="checkbox"]:checked',
          ),
          (input) => input.value,
        ),
      };
    case "device_connected":
      return { match: elements.cronDeviceMatch.value.trim() };
    case "webhook":
      return { event_name: elements.cronWebhookEvent.value.trim() };
    default:
      return {};
  }
}

function fillCronTriggerConfig(config = {}) {
  elements.cronFolderPath.value = config.path || "~/Downloads";
  elements.cronFolderPattern.value = config.pattern || "*";
  const operations = Array.isArray(config.operations)
    ? config.operations
    : ["create", "modify", "delete", "rename"];
  for (const input of elements.cronTriggerConfig.querySelectorAll(
    '[data-trigger-config="folder_change"] input[type="checkbox"]',
  )) {
    input.checked = operations.includes(input.value);
  }
  elements.cronDeviceMatch.value = config.match || "iPhone";
  elements.cronWebhookEvent.value = config.event_name || "custom_event";
}

function updateShellSessionCount(element, count) {
  const nextCount = String(count);
  if (element.textContent === nextCount) {
    return;
  }
  element.textContent = nextCount;
  element.classList.remove("is-updating");
  void element.offsetWidth;
  element.classList.add("is-updating");
  window.setTimeout(() => element.classList.remove("is-updating"), 450);
}

function preserveScroll(element, update) {
  const top = element.scrollTop;
  const atBottom = element.scrollHeight - top - element.clientHeight <= 2;
  update();
  element.scrollTop = atBottom ? element.scrollHeight : top;
}

function updateScrollableText(element, text) {
  if (element.textContent !== text) {
    preserveScroll(element, () => { element.textContent = text; });
  }
}

function renderShellSessionList(list, sessions, selectable = false) {
  const top = list.scrollTop;
  const atBottom = list.scrollHeight - top - list.clientHeight <= 2;
  if (!sessions.length) {
    list.textContent = "No shell sessions.";
    return;
  }
  if (!list.querySelector(".shell-session-entry")) list.replaceChildren();
  const entries = new Map([...list.querySelectorAll(".shell-session-entry")]
    .map((entry) => [entry.dataset.sessionName, entry]));
  for (const session of sessions) {
    let entry = entries.get(session.session_name);
    if (!entry) {
      entry = document.createElement("article");
      entry.className = "shell-session-entry";
      entry.dataset.sessionName = session.session_name;
      const heading = document.createElement("div");
      heading.className = "shell-session-entry-heading";
      if (selectable) {
        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.className = "shell-session-select";
        checkbox.setAttribute("aria-label", `Select shell session ${session.session_name}`);
        heading.append(checkbox);
      }
      const title = document.createElement("strong");
      heading.append(title);
      const status = document.createElement("small");
      const output = document.createElement("pre");
      const inspect = document.createElement("button");
      inspect.type = "button";
      inspect.className = "quiet-button";
      inspect.textContent = "Inspect";
      inspect.addEventListener("click", () => openShellSession(entry.dataset.sessionName));
      entry.append(heading, status, output, inspect);
      list.append(entry);
    }
    entries.delete(session.session_name);
    const checkbox = entry.querySelector(".shell-session-select");
    if (checkbox) {
      checkbox.checked = selectedShellSessions.has(session.session_name);
      checkbox.disabled = shellSessionBulkActionInFlight;
    }
    const title = entry.querySelector("strong");
    const status = entry.querySelector("small");
    const output = entry.querySelector("pre");
    title.textContent = session.session_name;
    status.textContent = `${session.status} · ${session.pwd || "Working directory unavailable"}`;
    updateScrollableText(output, session.output || "No output captured.");
  }
  for (const entry of entries.values()) entry.remove();
  list.scrollTop = atBottom ? list.scrollHeight : top;
}

function updateShellSessionSelection() {
  const sessionCount = latestShellSessions.length;
  const selectedCount = selectedShellSessions.size;
  const selectAll = elements.settingsShellSessionsSelectAll;
  selectAll.checked = sessionCount > 0 && selectedCount === sessionCount;
  selectAll.indeterminate = selectedCount > 0 && selectedCount < sessionCount;
  selectAll.disabled = sessionCount === 0 || shellSessionBulkActionInFlight;
  elements.settingsShellSessionsBulkActions.hidden = selectedCount === 0;
  elements.settingsShellSessionsSelectedCount.textContent = `${selectedCount} selected`;
  elements.settingsShellSessionsKillSelected.disabled =
    selectedCount === 0 || shellSessionBulkActionInFlight;
  for (const checkbox of elements.settingsShellSessionsList.querySelectorAll(".shell-session-select")) {
    checkbox.disabled = shellSessionBulkActionInFlight;
    checkbox.checked = selectedShellSessions.has(
      checkbox.closest(".shell-session-entry").dataset.sessionName,
    );
  }
}

function renderShellSessionDetails(session) {
  elements.shellSessionHeading.textContent = `Shell session: ${session.session_name}`;
  elements.shellSessionDetails.textContent =
    `Status: ${session.status} | PID: ${session.pid} | Working directory: ${session.pwd || "Unavailable"}`;
  updateScrollableText(elements.shellSessionCommands,
    session.commands.length ? session.commands.join("\n\n") : "No commands executed.");
  updateScrollableText(elements.shellSessionOutput, session.output || "No output captured.");
  elements.shellSessionTerminate.disabled = shellSessionActionInFlight || session.terminated;
  elements.shellSessionDelete.disabled = shellSessionActionInFlight || session.status !== "exited";
}

function openShellSession(name) {
  inspectedShellSession = name;
  setStatus(elements.shellSessionStatus, "");
  const session = latestShellSessions.find((item) => item.session_name === name);
  if (!session) return;
  renderShellSessionDetails(session);
  elements.shellSessionDialog.showModal();
}

let latestShellSessions = [];
function renderShellSessions(sessions) {
  if (!Array.isArray(sessions)) {
    throw new Error("Shell session response is invalid.");
  }
  latestShellSessions = sessions;
  const existingNames = new Set(sessions.map((session) => session.session_name));
  for (const name of selectedShellSessions) {
    if (!existingNames.has(name)) selectedShellSessions.delete(name);
  }
  if (elements.shellSessionDialog.open) {
    const session = sessions.find((item) => item.session_name === inspectedShellSession);
    if (session) renderShellSessionDetails(session);
    else {
      elements.shellSessionDialog.close();
      inspectedShellSession = null;
    }
  }
  const settingsVisible = !elements.settingsPanel.hidden
    && !elements.settingsShellSessionsPanel.hidden;
  if (settingsVisible) {
    updateShellSessionCount(elements.settingsShellSessionsCount, sessions.length);
    renderShellSessionList(elements.settingsShellSessionsList, sessions, true);
  }
  updateShellSessionSelection();
}

elements.cronTriggerType.addEventListener("change", updateCronTriggerFields);
updateCronTriggerFields();

async function refreshShellSessions() {
  const settingsVisible = !elements.settingsPanel.hidden
    && !elements.settingsShellSessionsPanel.hidden;
  if (!configured || !settingsVisible) {
    return;
  }
  if (shellSessionRefreshInFlight) {
    shellSessionRefreshPending = true;
    return new Promise((resolve) => shellSessionRefreshWaiters.push(resolve));
  }
  shellSessionRefreshInFlight = true;
  try {
    do {
      shellSessionRefreshPending = false;
      const revision = shellSessionRevision;
      try {
        const result = await api("/api/shell-sessions");
        if (revision !== shellSessionRevision) {
          shellSessionRefreshPending = true;
          continue;
        }
        renderShellSessions(result.sessions);
        if (settingsVisible) {
          setStatus(elements.settingsShellSessionsStatus, "");
        }
      } catch (error) {
        if (revision !== shellSessionRevision) {
          shellSessionRefreshPending = true;
          continue;
        }
        if (settingsVisible) {
          setStatus(elements.settingsShellSessionsStatus, `Could not refresh shell sessions: ${error.message}`);
        }
      }
    } while (shellSessionRefreshPending);
  } finally {
    shellSessionRefreshInFlight = false;
    for (const resolve of shellSessionRefreshWaiters.splice(0)) resolve();
  }
}

elements.settingsShellSessionsRefresh.addEventListener("click", () => {
  void refreshShellSessions();
});
elements.settingsShellSessionsSelectAll.addEventListener("change", () => {
  if (elements.settingsShellSessionsSelectAll.checked) {
    for (const session of latestShellSessions) {
      selectedShellSessions.add(session.session_name);
    }
  } else {
    selectedShellSessions.clear();
  }
  updateShellSessionSelection();
});
elements.settingsShellSessionsList.addEventListener("change", (event) => {
  const checkbox = event.target.closest?.(".shell-session-select");
  if (!checkbox) return;
  const name = checkbox.closest(".shell-session-entry")?.dataset.sessionName;
  if (!name) return;
  if (checkbox.checked) selectedShellSessions.add(name);
  else selectedShellSessions.delete(name);
  updateShellSessionSelection();
});
async function killAndDeleteSelectedShellSessions() {
  const names = [...selectedShellSessions];
  if (shellSessionBulkActionInFlight || !names.length) return;
  if (!window.confirm(`Kill and delete ${names.length} selected shell sessions?`)) return;
  shellSessionRevision += 1;
  shellSessionBulkActionInFlight = true;
  updateShellSessionSelection();
  setStatus(elements.settingsShellSessionsStatus, "");
  const results = await Promise.allSettled(names.map((session_name) =>
    api("/api/shell-sessions", { action: "close", session_name })));
  selectedShellSessions.clear();
  updateShellSessionSelection();
  await refreshShellSessions();
  const failures = results.filter((result) => result.status === "rejected");
  if (failures.length) {
    setStatus(
      elements.settingsShellSessionsStatus,
      `Could not kill and delete ${failures.length} of ${names.length} selected shell sessions.`,
    );
  }
  shellSessionBulkActionInFlight = false;
  updateShellSessionSelection();
}
elements.settingsShellSessionsKillSelected.addEventListener("click", () => {
  void killAndDeleteSelectedShellSessions();
});
elements.shellSessionClose.addEventListener("click", () => elements.shellSessionDialog.close());
elements.shellSessionDialog.addEventListener("close", () => { inspectedShellSession = null; });
async function changeShellSession(action) {
  const name = inspectedShellSession;
  if (!name || shellSessionActionInFlight) return;
  if (!window.confirm(`${action === "terminate" ? "Terminate" : "Delete"} shell session "${name}"?`)) return;
  shellSessionRevision += 1;
  shellSessionActionInFlight = true;
  elements.shellSessionTerminate.disabled = true;
  elements.shellSessionDelete.disabled = true;
  setStatus(elements.shellSessionStatus, "");
  try {
    const result = await api("/api/shell-sessions", { action, session_name: name });
    if (action === "delete") {
      renderShellSessions(latestShellSessions.filter((session) => session.session_name !== name));
    } else {
      renderShellSessions(latestShellSessions.map((session) => session.session_name === name ? result : session));
    }
  } catch (error) {
    setStatus(elements.shellSessionStatus, error.message);
  } finally {
    shellSessionActionInFlight = false;
    const session = latestShellSessions.find((item) => item.session_name === name);
    if (session && elements.shellSessionDialog.open) renderShellSessionDetails(session);
    void refreshShellSessions();
  }
}
elements.shellSessionTerminate.addEventListener("click", () => { void changeShellSession("terminate"); });
elements.shellSessionDelete.addEventListener("click", () => { void changeShellSession("delete"); });
setInterval(() => {
  if (authenticated) void refreshShellSessions();
}, 3000);

function applyChatSearch() {
  const query = elements.chatSearch.value.trim().toLocaleLowerCase();
  for (const button of elements.savedChats.querySelectorAll("[data-chat-id]")) {
    button.hidden = query.length > 0 && !button.textContent.toLocaleLowerCase().includes(query);
  }
}

function applySidebarSearch() {
  const query = elements.homeChatSearch.value.trim().toLocaleLowerCase();
  for (const button of elements.homeRecentChats.querySelectorAll("[data-chat-id]")) {
    button.hidden = query.length > 0 && !button.textContent.toLocaleLowerCase().includes(query);
  }
  for (const group of elements.homeRecentChats.querySelectorAll(".history-group")) {
    group.hidden = !group.querySelector("[data-chat-id]:not([hidden])");
  }
}

async function openSettingsSection(name) {
  closeMobileSidebar();
  try {
    showSettings(await api("/api/config"), false);
    selectSettingsTab(name);
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
  }
}

async function saveActiveChatTitle() {
  const title = elements.activeChatTitle.textContent.trim();
  if (!activeChatId || !title || title === elements.activeChatTitle.dataset.savedTitle) {
    elements.activeChatTitle.textContent = elements.activeChatTitle.dataset.savedTitle || "Chat";
    return;
  }
  try {
    const result = await api("/api/chats", {
      action: "rename",
      chat_id: activeChatId,
      title,
    });
    const savedTitle = result.chat?.title || title;
    elements.activeChatTitle.textContent = savedTitle;
    elements.activeChatTitle.dataset.savedTitle = savedTitle;
    await refreshHomeChats();
  } catch (error) {
    elements.activeChatTitle.textContent = elements.activeChatTitle.dataset.savedTitle || "Chat";
    setStatus(elements.connectionStatus, error.message);
  }
}

async function exportActiveChat() {
  if (!activeChatId) return;
  try {
    const chat = await api(`/api/sessions/${encodeURIComponent(activeChatId)}`);
    const file = new Blob([JSON.stringify({
      title: elements.activeChatTitle.textContent,
      exported_at: new Date().toISOString(),
      transcript: chat.transcript || [],
    }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${(elements.activeChatTitle.textContent || "loa-chat")
      .toLocaleLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "loa-chat"}.json`;
    link.click();
    URL.revokeObjectURL(url);
  } catch (error) {
    setStatus(elements.connectionStatus, `Could not export chat: ${error.message}`);
  }
}

async function deleteActiveChat() {
  if (!activeChatId || !window.confirm("Delete this conversation permanently?")) return;
  try {
    await api("/api/chats", { action: "delete", chat_id: activeChatId });
    await showHome();
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
}

function renderMcpControls() {
  let servers;
  try {
    servers = JSON.parse(elements.mcpServers.value || "[]");
  } catch {
    elements.mcpControls.textContent = "Fix the MCP server JSON to configure server toggles.";
    return;
  }
  if (!Array.isArray(servers)) {
    elements.mcpControls.textContent = "MCP server configuration must be a JSON array.";
    return;
  }
  elements.mcpControls.replaceChildren();
  for (const server of servers) {
    if (!server || typeof server.name !== "string") {
      continue;
    }
    const row = document.createElement("label");
    row.className = "extension-toggle";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = server.enabled === true;
    checkbox.dataset.serverName = server.name;
    const name = document.createElement("strong");
    name.textContent = server.name;
    row.append(checkbox, name);
    elements.mcpControls.append(row);
  }
}

function renderSkillControls(skills) {
  currentSkillCommands = skills.filter((skill) => skill.enabled);
  renderSkillAutocomplete();
  elements.skillsList.replaceChildren();
  if (!skills.length) {
    elements.skillsList.textContent = "No user skills installed. Create a Markdown skill below.";
    return;
  }
  for (const skill of skills) {
    const row = document.createElement("div");
    row.className = "extension-toggle skill-row";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = currentSkillStates[skill.name] === true;
    checkbox.dataset.skillName = skill.name;
    checkbox.setAttribute("aria-label", `Enable ${skill.name}`);
    const name = document.createElement("strong");
    name.textContent = skill.name;
    const kind = document.createElement("small");
    kind.textContent = `${skill.kind} skill`;
    const command = document.createElement("small");
    command.className = "skill-command";
    command.textContent = `Command: ${skill.command || "unavailable"}${
      skill.kind === "py" && !skill.enabled ? " (enable in Settings first)" : ""
    }`;
    const edit = document.createElement("button");
    edit.type = "button";
    edit.className = "quiet-button";
    edit.dataset.editSkill = skill.name;
    edit.textContent = "Edit";
    addButtonIcon(edit, menuIcons["chat-rename"], `Edit ${skill.name}`);
    row.append(checkbox, name, kind, command);
    row.append(edit);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "quiet-button danger-button always-icon-button";
    remove.dataset.deleteSkill = skill.name;
    remove.textContent = "Delete";
    addButtonIcon(remove, menuIcons["chat-delete"], `Delete ${skill.name}`);
    row.append(remove);
    elements.skillsList.append(row);
  }
}

function skillAutocompleteContext() {
  const input = elements.messageInput;
  const cursor = input.selectionStart ?? input.value.length;
  const beforeCursor = input.value.slice(0, cursor);
  const match = /(^|\s)\/([^\s]*)$/.exec(beforeCursor);
  if (!match) return null;
  return {
    start: cursor - match[0].length + match[1].length,
    end: cursor,
    query: match[2].toLocaleLowerCase(),
    key: `${cursor - match[0].length}:${match[2]}`,
  };
}

function renderSelectedSkillChips() {
  elements.selectedSkillChips.replaceChildren();
  for (const [name, skill] of selectedSkills) {
    const chip = document.createElement("span");
    chip.className = "selected-skill-chip";
    chip.append(document.createTextNode(skill.command));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${name} skill`);
    remove.addEventListener("click", () => {
      selectedSkills.delete(name);
      renderSelectedSkillChips();
    });
    chip.append(remove);
    elements.selectedSkillChips.append(chip);
  }
}

function clearSelectedSkills() {
  selectedSkills.clear();
  renderSelectedSkillChips();
}

function acceptSkillSuggestion(skill, context = skillAutocompleteContext()) {
  if (!context) return;
  const input = elements.messageInput;
  const before = input.value;
  input.value = `${before.slice(0, context.start)}${skill.command}${before.slice(context.end)}`;
  input.setSelectionRange(context.start + skill.command.length, context.start + skill.command.length);
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
  selectedSkills.set(skill.name, skill);
  dismissedSkillQuery = skillAutocompleteContext()?.key || context.key;
  activeSkillSuggestion = 0;
  renderSelectedSkillChips();
  input.focus();
  renderSkillAutocomplete();
}

function renderSkillAutocomplete() {
  const input = elements.messageInput;
  const context = skillAutocompleteContext();
  const matches = context
    ? currentSkillCommands.filter((skill) =>
      skill.command.toLocaleLowerCase().startsWith(`/${context.query}`),
    )
    : [];
  elements.skillAutocomplete.replaceChildren();
  elements.skillAutocomplete.hidden = !matches.length || dismissedSkillQuery === context?.key;
  input.setAttribute("aria-expanded", String(!elements.skillAutocomplete.hidden));
  if (elements.skillAutocomplete.hidden) return;

  activeSkillSuggestion = Math.min(activeSkillSuggestion, matches.length - 1);
  matches.forEach((skill, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "skill-autocomplete-item";
    button.setAttribute("role", "option");
    button.setAttribute("aria-selected", String(index === activeSkillSuggestion));
    const name = document.createElement("span");
    name.className = "skill-autocomplete-name";
    name.textContent = skill.name;
    button.append(name);
    button.addEventListener("mousedown", (event) => event.preventDefault());
    button.addEventListener("click", () => acceptSkillSuggestion(skill, context));
    elements.skillAutocomplete.append(button);
  });
}

async function openSkillEditor(name) {
  setStatus(elements.skillsStatus, `Loading ${name}...`);
  try {
    const skill = await api("/api/skills", { action: "read", name });
    editingSkillName = skill.name;
    elements.skillEditorName.textContent = skill.name;
    elements.skillEditorDescription.textContent =
      skill.description || "No description provided.";
    elements.skillEditorContent.value = skill.content;
    elements.skillEditor.hidden = false;
    setStatus(elements.skillsStatus, "");
    elements.skillEditorContent.focus();
  } catch (error) {
    setStatus(elements.skillsStatus, error.message);
  }
}

function closeSkillEditor() {
  editingSkillName = null;
  elements.skillEditor.hidden = true;
  elements.skillEditorContent.value = "";
}

async function loadAuthenticatedApplication() {
  try {
    const config = await api("/api/config");
    updateAllowAll(config.allow_all);
    updateReasoningEffort(config.reasoning_effort);
    configured = config.configured;
    elements.statusLine.textContent = `${config.name} | ${config.model}`;
    elements.modelPill.textContent = config.model || "";
    showSettings(config, !configured, !configured);
    elements.logoutButton.hidden = false;
    if (configured) {
      elements.settingsToggle.hidden = false;
      elements.chatsToggle.hidden = false;
      const bootstrap = await api("/api/bootstrap");
      updateReasoningEffort(bootstrap.reasoning_effort);
      if (bootstrap.active_chat_id && (
        bootstrap.running
        || bootstrap.pending_approval
        || bootstrap.pending_subagent_approval
        || bootstrap.active_subagents
      )) {
        const session = await api(`/api/sessions/${encodeURIComponent(bootstrap.active_chat_id)}`);
        showChatTranscript({ ...session, active_chat_id: bootstrap.active_chat_id });
      } else {
        await api("/api/chats", { action: "home" });
        await showHome();
      }
    } else {
      elements.homePanel.hidden = true;
      setStatus(elements.settingsStatus, "Save these settings to start chatting.");
    }
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
    setBusy(true);
  }
}

async function refreshChatList() {
  const result = await api(hiddenChatsMode ? "/api/chats?hidden=1" : archivedChatsMode ? "/api/chats?archived=1" : "/api/chats");
  pinConfigured = result.pin_configured;
  savedChatEntries = result.chats;
  activeChatId = result.active_chat_id;
  currentChatProjectId =
    result.chats.find((chat) => chat.id === activeChatId)?.project_id || null;
  elements.savedChats.replaceChildren();
  for (const chat of result.chats) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chat-choice";
    button.dataset.chatId = chat.id;
    button.setAttribute("aria-pressed", String(chat.id === selectedChatId));
    button.setAttribute("aria-current", chat.id === activeChatId ? "true" : "false");
    const title = document.createElement("strong");
    title.textContent = chat.title;
    const metadata = document.createElement("small");
    metadata.textContent = `${chat.id === activeChatId ? "Active · " : ""}${chat.updated_at.slice(0, 10)} — ${chat.summary}`;
    button.append(title, metadata);
    elements.savedChats.append(button);
  }
  const hasSelection = result.chats.some((chat) => chat.id === selectedChatId);
  if (!hasSelection) {
    selectedChatId = activeChatId;
    for (const button of elements.savedChats.querySelectorAll("[data-chat-id]")) {
      button.setAttribute("aria-pressed", String(button.dataset.chatId === selectedChatId));
    }
  }
  const selected = result.chats.find((chat) => chat.id === selectedChatId);
  elements.chatTitle.value = selected?.title || "";
  elements.chatOpen.disabled = !selected;
  elements.chatRename.disabled = !selected;
  elements.chatHide.disabled = !selected || archivedChatsMode;
  setMenuLabel(elements.chatHide, hiddenChatsMode ? "Unhide" : "Hide");
  setMenuLabel(elements.chatArchive, archivedChatsMode ? "Restore" : "Archive");
  setMenuLabel(elements.chatOpen, hiddenChatsMode || archivedChatsMode ? "View" : "Open / Switch");
  elements.chatsHeading.textContent = hiddenChatsMode ? "Hidden Chats" : archivedChatsMode ? "Archived Chats" : "Chats";
  elements.chatNew.hidden = hiddenChatsMode || archivedChatsMode;
  elements.chatDelete.disabled = !selected;
  elements.chatArchive.disabled = !selected || hiddenChatsMode;
  applyChatSearch();
}

async function openChat(chatId) {
  const transcript = await api("/api/chats", { action: "open", chat_id: chatId });
  showChatTranscript(transcript);
}

function requestHiddenPin(setup) {
  return new Promise((resolve) => {
    elements.hiddenPinForm.reset();
    elements.hiddenPinHeading.textContent = setup ? "Set up hidden chats PIN" : "Unlock hidden chats";
    elements.hiddenPinConfirmGroup.hidden = !setup;
    elements.hiddenPinConfirm.required = setup;
    setStatus(elements.hiddenPinStatus, "");
    const cancel = () => elements.hiddenPinDialog.close();
    const close = () => {
      elements.hiddenPinForm.removeEventListener("submit", submit);
      elements.hiddenPinCancel.removeEventListener("click", cancel);
      resolve(elements.hiddenPinDialog.returnValue === "ok");
    };
    const submit = async (event) => {
      event.preventDefault();
      try {
        await api("/api/chats", setup
          ? { action: "set_pin", pin: elements.hiddenPin.value, confirm_pin: elements.hiddenPinConfirm.value }
          : { action: "unlock", pin: elements.hiddenPin.value });
        pinConfigured = true;
        elements.hiddenPinDialog.close("ok");
      } catch (error) {
        setStatus(elements.hiddenPinStatus, error.message);
      }
    };
    elements.hiddenPinDialog.returnValue = "";
    elements.hiddenPinForm.addEventListener("submit", submit);
    elements.hiddenPinCancel.addEventListener("click", cancel);
    elements.hiddenPinDialog.addEventListener("close", close, { once: true });
    elements.hiddenPinDialog.showModal();
    elements.hiddenPin.focus();
  });
}

async function refreshPinConfigured() {
  const result = await api("/api/chats");
  pinConfigured = Boolean(result.pin_configured);
  return pinConfigured;
}

async function showChats() {
  setStatus(elements.homeStatus, "");
  try {
    await refreshChatList();
    elements.workspaceSidebar.hidden = !configured;
    elements.chatPanel.hidden = true;
    elements.homePanel.hidden = true;
    elements.settingsPanel.hidden = true;
    syncSettingsTheme();
    elements.projectsPanel.hidden = true;
    elements.chatsPanel.hidden = false;
    setStatus(elements.chatsStatus, "");
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
}

function showChatTranscript(result) {
  setStatus(elements.homeStatus, "");
  sessionPollGeneration += 1;
  if (typeof result.allow_all === "boolean") updateAllowAll(result.allow_all);
  updateOperatingMode(result.operating_mode || "interactive");
  updateChatUsage(result.usage, result.telemetry);
  activeChatId = result.active_chat_id;
  currentChatProjectId = result.chat?.project_id || null;
  readOnlyChat = Boolean(result.read_only);
  setActiveChatModel(result.model || settingsDefaultModel);
  setMenuLabel(elements.hideActiveChat, hiddenChatsMode ? "Unhide" : "Hide");
  setMenuLabel(elements.archiveActiveChat, readOnlyChat ? "Restore" : "Archive");
  elements.hideActiveChat.hidden = readOnlyChat;
  elements.archiveActiveChat.hidden = hiddenChatsMode;
  document.body.classList.toggle("theme-archived", readOnlyChat);
  document.body.classList.toggle("theme-hidden", !readOnlyChat && hiddenChatsMode);
  if (!activeChatId) {
    void showHome();
    return;
  }
  moveComposerTo(elements.chatPanel);
  elements.workspaceSidebar.hidden = !configured;
  elements.activeChatTitle.textContent = result.chat?.title
    || savedChatEntries.find((chat) => chat.id === activeChatId)?.title || "Chat";
  elements.activeChatTitle.dataset.savedTitle = elements.activeChatTitle.textContent;
  elements.activeChatTitle.contentEditable = String(!readOnlyChat);
  commandPending = false;
  stopRequested = false;
  showAllMessages = false;
  const transcript = result.transcript || [];
  displayedTranscript = JSON.stringify(transcript);
  const lastMessage = transcript[transcript.length - 1];
  assistantStreaming = Boolean(result.running && lastMessage?.role === "assistant");
  displayedTranscriptStreaming = assistantStreaming;
  renderVisibleTranscript(transcript, assistantStreaming, false);
  if (!transcript.length) {
    appendMessage({ role: "system", content: "New chat started." });
  }
  elements.chatsPanel.hidden = true;
  elements.settingsPanel.hidden = true;
  syncSettingsTheme();
  elements.projectsPanel.hidden = true;
  elements.homePanel.hidden = true;
  elements.chatPanel.hidden = false;
  elements.chatForm.hidden = readOnlyChat;
  document.querySelector(".attachment-list").hidden = readOnlyChat;
  elements.chatControls.hidden = false;
  elements.commandControls.hidden = true;
  renderQueue(result.queue, result.queue_revision);
  setBusy(Boolean(result.running), Boolean(result.paused));
  setStatus(elements.connectionStatus, readOnlyChat ? "Read only" : result.status || "");
  const pendingMain = result.pending_approval || result.pending_action;
  const pendingSubagent = result.pending_subagent_approval?.action;
  if (pendingMain) {
    showPendingAction(pendingMain);
  } else if (pendingSubagent) {
    showPendingAction(pendingSubagent);
    void pollSession(activeChatId);
  } else if (result.running || result.active_subagents) {
    void pollSession(activeChatId);
  }
  void refreshHomeChats(true).catch((error) => setStatus(elements.homeStatus, error.message));
  const openedChatId = activeChatId;
  scrollMessages(false);
  requestAnimationFrame(() => {
    if (activeChatId === openedChatId && !elements.chatPanel.hidden) scrollMessages(false);
  });
  if (!readOnlyChat) elements.messageInput.focus();
}

function updateStreamingAssistant(message) {
  const item = elements.messages.querySelector(".message.assistant.streaming");
  const body = item?.querySelector(".markdown-body");
  if (!item || !body) return false;
  const codeTexts = [];
  body.innerHTML = renderMarkdown(message.content || "", codeTexts);
  body.querySelectorAll(".copy-code").forEach((button, index) => {
    copyTexts.set(button, codeTexts[index]);
  });
  return true;
}

async function pollSession(chatId) {
  const generation = ++sessionPollGeneration;
  void pollImageGenerationProgress(() => generation !== sessionPollGeneration || !chatBusy);
  while (activeChatId === chatId && generation === sessionPollGeneration) {
    let pollInterval = 750;
    const modelRevision = modelSelectionRevision;
    try {
      const result = await api(`/api/sessions/${encodeURIComponent(chatId)}`);
      if (activeChatId !== chatId || generation !== sessionPollGeneration) return;
      updateChatUsage(result.usage, result.telemetry);
      syncPolledModel(result.model, modelRevision);
      renderQueue(result.queue, result.queue_revision);
      if (result.running) pollInterval = 120;
      if (!elements.allowAllButton.disabled) updateAllowAll(result.allow_all);
      updateOperatingMode(result.operating_mode || "interactive");
      if (!elements.reasoningEffortButton.disabled) {
        updateReasoningEffort(result.reasoning_effort);
      }
      const transcript = result.transcript || [];
      const snapshot = JSON.stringify(transcript);
      const lastMessage = transcript[transcript.length - 1];
      const streamingAssistant = Boolean(result.running && lastMessage?.role === "assistant");
      assistantStreaming = streamingAssistant;
      if (
        snapshot !== displayedTranscript
        || streamingAssistant !== displayedTranscriptStreaming
      ) {
        const shouldAutoScroll = isNearMessagesBottom();
        const scrollTop = elements.messages.scrollTop;
        let previousTranscript = [];
        try {
          previousTranscript = displayedTranscript ? JSON.parse(displayedTranscript) : [];
        } catch {
          previousTranscript = [];
        }
        const streamingOnly = streamingAssistant
          && previousTranscript.length === transcript.length
          && previousTranscript.length > 0
          && previousTranscript.slice(0, -1).every(
            (message, index) => JSON.stringify(message) === JSON.stringify(transcript[index])
          );
        if (streamingOnly && updateStreamingAssistant(lastMessage)) {
          scheduleMessageScroll(scrollTop, shouldAutoScroll);
          displayedTranscript = snapshot;
          displayedTranscriptStreaming = streamingAssistant;
          syncThinkingIndicator();
        } else {
        const blockStates = [...elements.messages.querySelectorAll("details.tool-round, details.tool-step")].map((d) => {
          const pre = d.querySelector(":scope > pre.tool-output");
          return {
            userOpened: d.dataset.userOpened === "1",
            scrollTop: pre ? pre.scrollTop : 0,
            scrolled: pre ? pre.scrollTop > 0 : false,
            atBottom: pre ? (pre.scrollHeight - pre.scrollTop - pre.clientHeight <= 6) : false,
          };
        });
        clearImageGenerationProgress();
        renderVisibleTranscript(transcript, streamingAssistant, false);
        [...elements.messages.querySelectorAll("details.tool-round, details.tool-step")].forEach((d, idx) => {
          const st = blockStates[idx];
          if (!st) return;
          if (st.userOpened) {
            d.open = true;
            d.dataset.userOpened = "1";
          }
          const pre = d.querySelector(":scope > pre.tool-output");
          if (pre && d.open) {
            pre.scrollTop = (st.atBottom && st.scrolled) ? pre.scrollHeight : st.scrollTop;
          }
        });
        scheduleMessageScroll(scrollTop, shouldAutoScroll);
        displayedTranscript = snapshot;
        displayedTranscriptStreaming = streamingAssistant;
        }
      }
      syncThinkingIndicator();
      if (result.chat?.title) {
        elements.activeChatTitle.textContent = result.chat.title;
        elements.activeChatTitle.dataset.savedTitle = result.chat.title;
      }
      if (result.chat) currentChatProjectId = result.chat.project_id || null;
      setStatus(elements.connectionStatus, result.status || "");
      const pendingMain = result.pending_approval || result.pending_action;
      const pendingSubagent = result.pending_subagent_approval?.action;
      if (pendingMain) {
        showPendingAction(pendingMain, isNearMessagesBottom());
        return;
      }
      if (pendingSubagent) {
        showPendingAction(pendingSubagent, isNearMessagesBottom());
        if (!result.running) {
          setBusy(false);
          pollInterval = 1000;
        } else {
          setBusy(true, Boolean(result.paused));
        }
      } else {
        if (pendingSubagentApprovalId) {
          pendingSubagentApprovalId = null;
          displayedPendingAction = "";
          commandPending = false;
          elements.commandControls.hidden = true;
        }
        if (!result.running) {
          clearImageGenerationProgress();
          if (result.error) {
            appendMessage({ role: "system", content: result.error }, {
              autoScroll: isNearMessagesBottom(),
            });
            setStatus(elements.connectionStatus, result.error);
          }
          setBusy(false);
          if (!result.active_subagents) {
            return;
          }
          pollInterval = 1000;
        } else {
          setBusy(true, Boolean(result.paused));
        }
      }
    } catch (error) {
      setStatus(elements.connectionStatus, `Could not refresh chat: ${error.message}`);
    }
    await new Promise((resolve) => setTimeout(resolve, pollInterval));
  }
}

async function loadApplication() {
  const linkPassword = fragmentPassword;
  fragmentPassword = null;
  try {
    const auth = await api("/auth/status");
    if (auth.password_configured) {
      const session = await api("/auth/session");
      if (session.authenticated) {
        authenticated = true;
        await loadAuthenticatedApplication();
        return;
      }
      if (linkPassword !== null) {
        elements.loginPanel.hidden = false;
        elements.workspaceSidebar.hidden = true;
        elements.homePanel.hidden = true;
        elements.projectsPanel.hidden = true;
        elements.chatPanel.hidden = true;
        await signIn(linkPassword, true, auth.allow_http_auto_login === true);
        return;
      }
    }
    elements.loginPanel.hidden = false;
    elements.homePanel.hidden = true;
    elements.projectsPanel.hidden = true;
    elements.chatPanel.hidden = true;
    elements.chatForm.hidden = true;
    elements.settingsPanel.hidden = true;
    syncSettingsTheme();
    elements.chatsPanel.hidden = true;
    setBusy(true);
    if (!auth.password_configured) {
      setStatus(elements.loginStatus, "Set a web password in the LOA terminal, then reload this page.");
      elements.webPassword.disabled = true;
      elements.loginForm.querySelector("button").disabled = true;
      return;
    }
    elements.webPassword.focus();
  } catch (error) {
    setStatus(elements.loginStatus, error.message);
  }
}

function canSendCredentialsSafely(allowHttpAutoLogin) {
  return window.location.protocol === "https:" || allowHttpAutoLogin;
}

async function signIn(password, fromFragment = false, allowHttpAutoLogin = false) {
  if (fromFragment && !canSendCredentialsSafely(allowHttpAutoLogin)) {
    setStatus(
      elements.loginStatus,
      "Auto-login was not sent: use HTTPS, localhost, or connect through Tailscale.",
    );
    return;
  }
  setStatus(elements.loginStatus, "Signing in...");
  try {
    await api("/auth/login", { password, auto_login: fromFragment });
    authenticated = true;
    elements.webPassword.value = "";
    elements.loginPanel.hidden = true;
    await loadAuthenticatedApplication();
  } catch (error) {
    setStatus(elements.loginStatus, error.message);
  }
}

elements.loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await signIn(elements.webPassword.value);
});

elements.settingsToggle.addEventListener("click", async () => {
  try {
    showSettings(await api("/api/config"), false);
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
});

let sidebarAnimTimer = null;
elements.sidebarCollapse.addEventListener("click", () => {
  if (!document.body.classList.contains("chat-responding")) {
    clearTimeout(sidebarAnimTimer);
    document.body.classList.add("sidebar-animating");
    sidebarAnimTimer = setTimeout(() => {
      document.body.classList.remove("sidebar-animating");
    }, 220);
  }
  document.body.classList.toggle("sidebar-collapsed");
  updateSidebarToggleLabel();
});
elements.sidebarSearchToggle.addEventListener("click", () => {
  const isOpen = elements.workspaceSidebar.classList.toggle("sidebar-search-open");
  elements.sidebarSearchToggle.setAttribute("aria-expanded", String(isOpen));
  document.querySelector(".sidebar-search").hidden = !isOpen;
  if (isOpen) {
    elements.homeChatSearch.focus();
  } else {
    elements.homeChatSearch.value = "";
    applySidebarSearch();
  }
});
elements.homeChatSearch.addEventListener("input", applySidebarSearch);
elements.chatActionsToggle.addEventListener("click", () => {
  const isOpen = elements.chatActionsMenu.hidden;
  elements.chatActionsMenu.hidden = !isOpen;
  elements.chatActionsToggle.setAttribute("aria-expanded", String(isOpen));
});
elements.modelPill.addEventListener("click", () => {
  if (elements.modelPill.disabled) return;
  const isOpen = elements.modelMenu.hidden;
  elements.modelMenu.hidden = !isOpen;
  elements.modelPill.setAttribute("aria-expanded", String(isOpen));
});
elements.modelMenu.addEventListener("click", async (event) => {
  const item = event.target.closest("button[data-model-id]");
  if (item) await chooseChatModel(item.dataset.modelId);
});
document.addEventListener("click", (event) => {
  if (!elements.chatActionsMenu.contains(event.target)
      && !elements.chatActionsToggle.contains(event.target)) {
    elements.chatActionsMenu.hidden = true;
    elements.chatActionsToggle.setAttribute("aria-expanded", "false");
  }
  if (!elements.modelMenu.contains(event.target)
      && !elements.modelPill.contains(event.target)) {
    closeModelMenu();
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !elements.chatActionsMenu.hidden) {
    elements.chatActionsMenu.hidden = true;
    elements.chatActionsToggle.setAttribute("aria-expanded", "false");
    elements.chatActionsToggle.focus();
  }
  if (event.key === "Escape" && !elements.modelMenu.hidden) {
    closeModelMenu();
    elements.modelPill.focus();
  }
});
elements.activeChatTitle.addEventListener("blur", () => { void saveActiveChatTitle(); });
elements.activeChatTitle.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    elements.activeChatTitle.blur();
  }
  if (event.key === "Escape") {
    elements.activeChatTitle.textContent = elements.activeChatTitle.dataset.savedTitle || "Chat";
    elements.activeChatTitle.blur();
  }
});
function closeChatActionsMenu() {
  elements.chatActionsMenu.hidden = true;
  elements.chatActionsToggle.setAttribute("aria-expanded", "false");
}

elements.exportChat.addEventListener("click", () => {
  closeChatActionsMenu();
  void exportActiveChat();
});
elements.deleteActiveChat.addEventListener("click", () => {
  closeChatActionsMenu();
  void deleteActiveChat();
});
elements.hideActiveChat.addEventListener("click", async () => {
  closeChatActionsMenu();
  if (!activeChatId || readOnlyChat) return;
  try {
    if (!hiddenChatsMode && !pinConfigured) {
      if (!await refreshPinConfigured() && !await requestHiddenPin(true)) return;
    }
    const result = await api("/api/chats", {
      action: hiddenChatsMode ? "unhide" : "hide",
      chat_id: activeChatId,
    });
    activeChatId = result.active_chat_id;
    await showHome();
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
});
elements.archiveActiveChat.addEventListener("click", async () => {
  closeChatActionsMenu();
  if (!activeChatId) return;
  try {
    const result = await api("/api/chats", {
      action: readOnlyChat ? "unarchive" : "archive",
      chat_id: activeChatId,
    });
    activeChatId = result.active_chat_id;
    await showHome();
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
});

elements.homeSettings.addEventListener("click", async () => {
  closeMobileSidebar();
  try {
    showSettings(await api("/api/config"), false);
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
  }
});

elements.homeProjectList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-sidebar-project-id]");
  if (!button) return;
  const project = projectEntries.find((item) => item.id === button.dataset.sidebarProjectId);
  if (!project) return;
  button.disabled = true;
  try {
    closeMobileSidebar();
    await showProjectWorkspace(project.id);
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
  } finally {
    button.disabled = false;
  }
});

elements.sidebarNewProject.addEventListener("click", () => openProjectDialog());
elements.homeExploreProject.addEventListener("click", () => {
  closeMobileSidebar();
  void showProjects();
});
elements.homeShellSessions.addEventListener("click", () => {
  void openSettingsSection("shell-sessions");
});
elements.homeScheduledJobs.addEventListener("click", () => {
  void openSettingsSection("cronjobs");
});

elements.projectWorkspaceEdit.addEventListener("click", () => {
  const project = projectEntries.find((item) => item.id === activeWorkspaceProjectId);
  if (project) openProjectDialog(project);
});

elements.projectWorkspaceDelete.addEventListener("click", async () => {
  const project = projectEntries.find((item) => item.id === activeWorkspaceProjectId);
  if (!project || !window.confirm(
    `Delete project "${project.name}"? Chats will be kept and unassigned. Its memories will become global.`,
  )) return;
  try {
    await api("/api/projects", { action: "delete", project_id: project.id });
    activeWorkspaceProjectId = null;
    await refreshProjectData();
    await showHome();
  } catch (error) {
    setStatus(elements.projectWorkspaceStatus, error.message);
  }
});

elements.projectDialogClose.addEventListener("click", () => elements.projectDialog.close());
elements.projectDialogCancel.addEventListener("click", () => elements.projectDialog.close());
elements.projectDialog.addEventListener("close", () => { editingProjectId = null; });
elements.projectDialogForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const action = editingProjectId ? "update" : "create";
  const payload = {
    action,
    name: elements.projectDialogName.value,
    directory: elements.projectDialogDirectory.value,
    description: elements.projectDialogDescription.value,
  };
  if (editingProjectId) payload.project_id = editingProjectId;
  setStatus(elements.projectDialogStatus, action === "create" ? "Creating project..." : "Saving project...");
  try {
    const result = await api("/api/projects", payload);
    const projectId = result.project?.id || editingProjectId;
    elements.projectDialog.close();
    await refreshProjectData(projectId);
    if (projectId) await showProjectWorkspace(projectId);
  } catch (error) {
    setStatus(elements.projectDialogStatus, error.message);
  }
});

elements.projectChatList.addEventListener("click", async (event) => {
  const chatButton = event.target.closest("button[data-project-chat-id]");
  if (chatButton) {
    try {
      showChatTranscript(await api("/api/chats", {
        action: "open",
        chat_id: chatButton.dataset.projectChatId,
      }));
    } catch (error) {
      setStatus(elements.projectWorkspaceStatus, error.message);
    }
  }
});

elements.homeLogout.addEventListener("click", () => elements.logoutButton.click());

async function unlockHiddenChats() {
  closeMobileSidebar();
  setStatus(elements.homeStatus, "");
  if (!pinConfigured) {
    try {
      await refreshPinConfigured();
    } catch (error) {
      setStatus(elements.homeStatus, error.message);
      return;
    }
    if (!pinConfigured) {
      setStatus(elements.homeStatus, "Hide a chat first to set up a PIN.");
      return;
    }
  }
  if (await requestHiddenPin(false)) {
    hiddenChatsMode = true;
    document.body.classList.add("theme-hidden");
    selectedChatId = null;
    try {
      await refreshHomeChats();
      elements.sidebarHiddenBanner.hidden = false;
      if (!elements.chatsPanel.hidden) {
        elements.chatsPanel.hidden = true;
        if (activeChatId) elements.chatPanel.hidden = false;
        else elements.homePanel.hidden = false;
      }
      setStatus(elements.homeStatus, "");
    } catch (error) {
      setStatus(elements.homeStatus, error.message);
    }
  }
}

async function lockHiddenChats() {
  try {
    await api("/api/chats", { action: "home" });
    hiddenChatsMode = false;
    await showHome();
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
  }
}

elements.homeHiddenChats.addEventListener("click", unlockHiddenChats);
elements.sidebarHiddenChats.addEventListener("click", unlockHiddenChats);
elements.sidebarHiddenLock.addEventListener("click", lockHiddenChats);
elements.homeArchivedChats.addEventListener("click", openArchivedChats);
elements.sidebarArchivedChats.addEventListener("click", () => {
  closeMobileSidebar();
  void openArchivedChats();
});
elements.archivedChatsClose.addEventListener("click", () => elements.archivedChatsDialog.close());
elements.archivedChatsSearch.addEventListener("input", filterArchivedChats);
elements.archivedChatsList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-archived-action]");
  const row = button?.closest("[data-archived-chat-id]");
  if (!button || !row) return;
  const chatId = row.dataset.archivedChatId;
  try {
    if (button.dataset.archivedAction === "view") {
      const transcript = await api("/api/chats", { action: "open", chat_id: chatId });
      elements.archivedChatsDialog.close();
      showChatTranscript(transcript);
      return;
    }
    if (button.dataset.archivedAction === "restore") {
      await api("/api/chats", { action: "unarchive", chat_id: chatId });
    } else if (button.dataset.archivedAction === "delete") {
      const chat = row.querySelector("strong")?.textContent || "this chat";
      if (!window.confirm(`Permanently delete "${chat}"?`)) return;
      await api("/api/chats", { action: "delete", chat_id: chatId });
    }
    const result = await api("/api/chats?archived=1");
    renderArchivedChats(result.chats || []);
    if (activeWorkspaceProjectId) await refreshProjectWorkspace();
    setStatus(elements.archivedChatsStatus, "");
  } catch (error) {
    setStatus(elements.archivedChatsStatus, error.message);
  }
});

elements.homeNewChat.addEventListener("click", async () => {
  closeMobileSidebar();
  await showHome();
});

elements.homeRecentChats.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-chat-id]");
  if (!button) {
    return;
  }
  closeMobileSidebar();
  try {
    showChatTranscript(await api("/api/chats", {
      action: "open",
      chat_id: button.dataset.chatId,
    }));
  } catch (error) {
    setStatus(elements.homeStatus, error.message);
    await refreshHomeChats();
  }
});

elements.chatsToggle.addEventListener("click", showChats);

elements.chatsClose.addEventListener("click", async () => {
  elements.chatsPanel.hidden = true;
  if (activeChatId) {
    elements.chatPanel.hidden = false;
  } else {
    if (hiddenChatsMode) {
      try {
        await api("/api/chats", { action: "home" });
      } catch (error) {
        setStatus(elements.chatsStatus, error.message);
        elements.chatsPanel.hidden = false;
        return;
      }
    }
    await showHome();
  }
});

elements.savedChats.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-chat-id]");
  if (!button) {
    return;
  }
  selectedChatId = button.dataset.chatId;
  for (const choice of elements.savedChats.querySelectorAll("[data-chat-id]")) {
    choice.setAttribute("aria-pressed", String(choice === button));
  }
  const title = button.querySelector("strong");
  elements.chatTitle.value = title?.textContent || "";
  elements.chatOpen.disabled = false;
  elements.chatRename.disabled = false;
  elements.chatHide.disabled = archivedChatsMode;
  elements.chatDelete.disabled = false;
  elements.chatArchive.disabled = hiddenChatsMode;
});

elements.chatSearch.addEventListener("input", applyChatSearch);

elements.chatOpen.addEventListener("click", async () => {
  if (!selectedChatId) {
    return;
  }
  try {
    showChatTranscript(await api("/api/chats", {
      action: "open",
      chat_id: selectedChatId,
    }));
  } catch (error) {
    setStatus(elements.chatsStatus, error.message);
  }
});

elements.chatNew.addEventListener("click", async () => {
  await showHome();
});

elements.chatRename.addEventListener("click", async () => {
  if (!selectedChatId) {
    return;
  }
  try {
    const result = await api("/api/chats", {
      action: "rename",
      chat_id: selectedChatId,
      title: elements.chatTitle.value,
    });
    await refreshChatList();
    setStatus(elements.chatsStatus, "Chat renamed.");
    if (result.active_chat_id === selectedChatId) {
      activeChatId = result.active_chat_id;
    }
  } catch (error) {
    setStatus(elements.chatsStatus, error.message);
  }
});

elements.chatHide.addEventListener("click", async () => {
  if (!selectedChatId) return;
  try {
    if (!hiddenChatsMode && !pinConfigured) {
      if (!await refreshPinConfigured() && !await requestHiddenPin(true)) return;
    }
    const result = await api("/api/chats", {
      action: hiddenChatsMode ? "unhide" : "hide",
      chat_id: selectedChatId,
    });
    activeChatId = result.active_chat_id;
    selectedChatId = null;
    await refreshChatList();
    setStatus(elements.chatsStatus, hiddenChatsMode ? "Chat unhidden." : "Chat hidden.");
  } catch (error) {
    setStatus(elements.chatsStatus, error.message);
  }
});

elements.chatDelete.addEventListener("click", async () => {
  if (!selectedChatId) {
    return;
  }
  const selected = savedChatEntries.find((chat) => chat.id === selectedChatId);
  if (!window.confirm(`Permanently delete "${selected?.title || "this chat"}"?`)) return;
  try {
    const result = await api("/api/chats", {
      action: "delete",
      chat_id: selectedChatId,
    });
    showChatTranscript(result);
    selectedChatId = result.active_chat_id;
  } catch (error) {
    setStatus(elements.chatsStatus, error.message);
  }
});

elements.chatArchive.addEventListener("click", async () => {
  if (!selectedChatId) return;
  try {
    const result = await api("/api/chats", {
      action: archivedChatsMode ? "unarchive" : "archive",
      chat_id: selectedChatId,
    });
    activeChatId = result.active_chat_id;
    selectedChatId = null;
    await refreshChatList();
    setStatus(elements.chatsStatus, archivedChatsMode ? "Chat restored." : "Chat archived.");
  } catch (error) {
    setStatus(elements.chatsStatus, error.message);
  }
});

elements.homeToggle.addEventListener("click", async () => {
  try {
    await api("/api/chats", { action: "home" });
    await showHome();
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  }
});

elements.settingsTabs.addEventListener("click", (event) => {
  const button = event.target.closest("[data-tab]");
  if (button) {
    selectSettingsTab(button.dataset.tab);
  }
});

elements.saveProfile.addEventListener("click", async () => {
  setStatus(elements.profileStatus, "Saving...");
  try {
    await api("/api/profile", {
      profile: {
        name: elements.profileName.value,
        preferences: elements.profilePreferences.value,
        hardware: elements.profileHardware.value,
        routines: elements.profileRoutines.value,
        goals: elements.profileGoals.value,
        notes: elements.profileNotes.value,
      },
    });
    elements.homeProfileName.textContent = elements.profileName.value.trim() || "Local User";
    setStatus(elements.profileStatus, "About Me profile saved locally and added to LOA's context.");
  } catch (error) {
    setStatus(elements.profileStatus, error.message);
  }
});

elements.projectCreate.addEventListener("click", async () => {
  setStatus(elements.projectStatus, "Creating project...");
  try {
    const result = await api("/api/projects", {
      action: "create",
      name: elements.projectName.value,
      directory: elements.projectDirectory.value,
      description: elements.projectDescription.value,
    });
    const project = result.project;
    elements.projectName.value = "";
    elements.projectDirectory.value = "";
    elements.projectDescription.value = "";
    const updated = await api("/api/projects");
    renderProjects(updated.projects, project.id);
    setStatus(elements.projectStatus, `Created ${project.name}.`);
  } catch (error) {
    setStatus(elements.projectStatus, error.message);
  }
});

elements.projectSelection.addEventListener("change", () => {
  const project = projectEntries.find(
    (item) => item.id === elements.projectSelection.value,
  );
  elements.projectName.value = project?.name || "";
  elements.projectDirectory.value = project?.directory || "";
  elements.projectDescription.value = project?.description || "";
  elements.projectUpdate.disabled = !project;
  elements.projectDelete.disabled = !project;
});

elements.projectUpdate.addEventListener("click", async () => {
  const projectId = elements.projectSelection.value;
  if (!projectId) return;
  try {
    const result = await api("/api/projects", {
      action: "update",
      project_id: projectId,
      name: elements.projectName.value,
      directory: elements.projectDirectory.value,
      description: elements.projectDescription.value,
    });
    renderProjects(result.projects, projectId);
    setStatus(elements.projectStatus, "Project details saved.");
  } catch (error) {
    setStatus(elements.projectStatus, error.message);
  }
});

elements.projectAssignChat.addEventListener("click", async () => {
  if (!activeChatId || readOnlyChat) {
    return;
  }
  try {
    await api("/api/projects", {
      action: "assign_chat",
      chat_id: activeChatId,
      project_id: elements.projectSelection.value || null,
    });
    setStatus(elements.projectStatus, "Project assigned to the current chat.");
  } catch (error) {
    setStatus(elements.projectStatus, error.message);
  }
});

elements.projectDelete.addEventListener("click", async () => {
  const projectId = elements.projectSelection.value;
  const project = projectEntries.find((item) => item.id === projectId);
  if (!project || !window.confirm(`Delete project "${project.name}"? Chats will be kept and unassigned. Its memories will become global.`)) {
    return;
  }
  try {
    const result = await api("/api/projects", {
      action: "delete",
      project_id: projectId,
    });
    renderProjects(result.projects);
    setStatus(elements.projectStatus, "Project deleted. Chats were kept and memories are now global.");
  } catch (error) {
    setStatus(elements.projectStatus, error.message);
  }
});

elements.brainSearch.addEventListener("input", async () => {
  try {
    await loadBrainEntries();
  } catch (error) {
    setStatus(elements.brainStatus, error.message);
  }
});

elements.brainProjectFilter.addEventListener("change", async () => {
  try {
    await loadBrainEntries();
  } catch (error) {
    setStatus(elements.brainStatus, error.message);
  }
});

elements.brainAdd.addEventListener("click", async () => {
  setStatus(elements.brainStatus, "Saving memory...");
  try {
    const result = await api("/api/brain", {
      action: "add",
      content: elements.brainContent.value,
      category: elements.brainCategory.value || "fact",
      project_id: elements.brainAddProject.value || null,
    });
    elements.brainContent.value = "";
    await loadBrainEntries();
    setStatus(elements.brainStatus, "Memory saved locally.");
  } catch (error) {
    setStatus(elements.brainStatus, error.message);
  }
});

elements.brainEntries.addEventListener("click", async (event) => {
  const row = event.target.closest("[data-brain-entry]");
  if (!row) return;
  try {
    await openBrainEntry(row.dataset.brainEntry);
  } catch (error) {
    setStatus(elements.brainStatus, error.message);
  }
});

async function saveBrainEntry() {
  if (!activeBrainEntryId) return;
  setStatus(elements.brainEntryStatus, "Saving changes...");
  try {
    await api("/api/brain", {
      action: "update",
      id: activeBrainEntryId,
      content: elements.brainEntryContent.value,
      category: elements.brainEntryCategory.value,
      project_id: elements.brainEntryProject.value || null,
    });
    await loadBrainEntries();
    elements.brainEntryDialog.close();
    activeBrainEntryId = null;
    setStatus(elements.brainStatus, "Memory updated.");
  } catch (error) {
    setStatus(elements.brainEntryStatus, error.message);
  }
}

elements.brainEntrySave.addEventListener("click", saveBrainEntry);
elements.brainEntryContent.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
    event.preventDefault();
    void saveBrainEntry();
  }
});
elements.brainEntryDelete.addEventListener("click", async () => {
  if (!activeBrainEntryId || !window.confirm("Delete this memory? This cannot be undone.")) {
    return;
  }
  try {
    await api("/api/brain", { action: "delete", id: activeBrainEntryId });
    await loadBrainEntries();
    elements.brainEntryDialog.close();
    activeBrainEntryId = null;
    setStatus(elements.brainStatus, "Memory deleted.");
  } catch (error) {
    setStatus(elements.brainEntryStatus, error.message);
  }
});
for (const button of [elements.brainEntryClose, elements.brainDialogClose]) {
  button.addEventListener("click", () => {
    elements.brainEntryDialog.close();
    activeBrainEntryId = null;
  });
}

elements.cronSave.addEventListener("click", async () => {
  const editing = Boolean(editingCronJobId);
  const payload = {
    action: editing ? "update" : "create",
    name: elements.cronName.value,
    schedule: elements.cronTriggerType.value === "schedule" ? elements.cronSchedule.value : "",
    trigger_type: elements.cronTriggerType.value,
    trigger_config: currentCronTriggerConfig(),
    cooldown_seconds: Number(elements.cronCooldown.value),
    payload: elements.cronPayload.value,
    action_type: elements.cronActionType.value,
    auto_approve: elements.cronAutoApprove.checked,
    one_time: elements.cronOneTime.checked,
  };
  if (editing) {
    payload.job_id = editingCronJobId;
  }
  const oneTimeNotice = payload.one_time
    ? "\n[ONE-TIME] It will disable itself after its first execution."
    : "\nOne-time: No";
  const approvalNotice = payload.auto_approve
    ? "Yes (runs automatically without further prompts)"
    : "No";
  const warning = `This job will run automatically in the background when enabled.\n\nTrigger: ${cronTriggerDescription(payload)}\nCooldown: ${payload.cooldown_seconds} seconds\nAction type: ${payload.action_type}\nPre-approved execution: ${approvalNotice}\nAction: ${payload.payload}${oneTimeNotice}\n\n${editing ? "Apply these changes?" : "Create this job?"}`;
  if (!window.confirm(warning)) {
    return;
  }
  try {
    const result = await api("/api/cronjobs", payload);
    renderCronJobs(result.jobs || []);
    editingCronJobId = null;
    elements.cronName.value = "";
    elements.cronSchedule.value = "";
    elements.cronTriggerType.value = "schedule";
    fillCronTriggerConfig();
    elements.cronCooldown.value = "60";
    updateCronTriggerFields();
    elements.cronPayload.value = "";
    elements.cronActionType.value = "prompt";
    elements.cronAutoApprove.checked = true;
    elements.cronOneTime.checked = false;
    setMenuLabel(elements.cronSave, "Create job");
    elements.cronCancelEdit.hidden = true;
    setStatus(elements.cronStatus, editing ? "Job updated." : "Job created.");
  } catch (error) {
    setStatus(elements.cronStatus, error.message);
  }
});

elements.cronCancelEdit.addEventListener("click", () => {
  editingCronJobId = null;
  elements.cronName.value = "";
  elements.cronSchedule.value = "";
  elements.cronTriggerType.value = "schedule";
  fillCronTriggerConfig();
  elements.cronCooldown.value = "60";
  updateCronTriggerFields();
  elements.cronPayload.value = "";
  elements.cronActionType.value = "prompt";
  elements.cronAutoApprove.checked = true;
  elements.cronOneTime.checked = false;
  setMenuLabel(elements.cronSave, "Create job");
  elements.cronCancelEdit.hidden = true;
});

elements.cronjobsList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-cron-action]");
  if (!button) {
    return;
  }
  try {
    const job = (await api("/api/cronjobs")).jobs.find((item) => item.id === button.dataset.jobId);
    if (!job) {
      setStatus(elements.cronStatus, "Job no longer exists.");
      return;
    }
    const operation = button.dataset.cronAction;
    if (operation === "edit") {
      editingCronJobId = job.id;
      elements.cronName.value = job.name;
      elements.cronSchedule.value = job.schedule;
      const triggerType = job.trigger_type || "schedule";
      elements.cronTriggerType.value = triggerType === "folder_new_file"
        ? "folder_change"
        : triggerType;
      const triggerConfig = { ...(job.trigger_config || {}) };
      if (triggerType === "folder_new_file" && !Array.isArray(triggerConfig.operations)) {
        triggerConfig.operations = ["create"];
      }
      fillCronTriggerConfig(triggerConfig);
      elements.cronCooldown.value = String(job.cooldown_seconds ?? 60);
      updateCronTriggerFields();
      elements.cronPayload.value = job.payload;
      elements.cronActionType.value = job.action_type || "prompt";
      elements.cronAutoApprove.checked = job.auto_approve !== false;
      elements.cronOneTime.checked = Boolean(job.one_time || job.run_once);
      setMenuLabel(elements.cronSave, "Save job changes");
      elements.cronCancelEdit.hidden = false;
    } else if (operation === "logs") {
      const result = await api(`/api/cronjobs/${encodeURIComponent(job.id)}/history`);
      elements.cronHistory.textContent = result.history.length
        ? result.history.map((item) => `${item.started_at} · ${item.status}\n${item.output}`).join("\n\n")
        : "No execution history.";
    } else if (operation === "toggle") {
      if (!window.confirm(
        `${job.enabled ? "Disable" : "Enable"} "${job.name}" (${cronTriggerDescription(job)})? Enabled jobs run automatically in the background.\n\nCooldown: ${job.cooldown_seconds ?? 60} seconds\nAction type: ${job.action_type || "prompt"}\nPre-approved execution: ${
          job.auto_approve
            ? "Yes (runs automatically without further prompts)"
            : "No"
        }\nAction: ${job.payload}\n${job.one_time || job.run_once ? "[ONE-TIME] Yes; disable after first execution." : "One-time: No"}`,
      )) {
        return;
      }
      const result = await api("/api/cronjobs", {
        action: "toggle",
        job_id: job.id,
        enabled: !job.enabled,
      });
      renderCronJobs(result.jobs || []);
    } else if (operation === "run") {
      if (!window.confirm(
        `Run "${job.name}" now?\n\nTrigger: ${cronTriggerDescription(job)}\nAction: ${job.payload}\n${job.one_time || job.run_once ? "[ONE-TIME] Yes; this first execution will complete and disable the job." : "One-time: No"}\n\nThis runs the prompt now; any proposed external action still needs approval.`,
      )) {
        return;
      }
      const result = await api("/api/cronjobs", { action: "run", job_id: job.id });
      setStatus(elements.cronStatus, result.output);
      elements.cronHistory.textContent = (result.history || [])
        .map((item) => `${item.started_at} · ${item.status}\n${item.output}`)
        .join("\n\n");
    } else if (operation === "delete") {
      if (!window.confirm(
        `Permanently delete "${job.name}" and its execution history?\n\nTrigger: ${cronTriggerDescription(job)}\nAction: ${job.payload}\n${job.one_time || job.run_once ? "[ONE-TIME] Yes" : "One-time: No"}`,
      )) {
        return;
      }
      const result = await api("/api/cronjobs", { action: "delete", job_id: job.id });
      renderCronJobs(result.jobs || []);
      setStatus(elements.cronStatus, "Job deleted.");
    }
  } catch (error) {
    setStatus(elements.cronStatus, error.message);
  }
});

elements.resetHost.addEventListener("click", () => {
  elements.ollamaHost.value = defaultOllamaHost;
  setStatus(elements.settingsStatus, "Default host restored. Save settings to keep it.");
});

function imageGenSettingsPayload() {
  return {
    enabled: elements.imageGenEnabled.checked,
    provider: elements.imageGenProvider.value,
    model: elements.imageGenModel.value.trim(),
    api_key: elements.imageGenApiKey.value,
    clear_api_key: elements.imageGenClearKey.checked,
    size: elements.imageGenSize.value,
    quality: elements.imageGenQuality.value,
  };
}

elements.imageGenProvider.addEventListener("change", () => {
  const defaultModels = {
    openai: "gpt-image-1",
    gemini: "gemini-2.5-flash-image",
    local_coreml_sd: "apple/coreml-stable-diffusion-2-1-base",
  };
  if (Object.values(defaultModels).includes(elements.imageGenModel.value.trim())) {
    elements.imageGenModel.value = defaultModels[elements.imageGenProvider.value];
  }
});

elements.imageGenClearKey.addEventListener("change", () => {
  elements.imageGenApiKey.disabled = elements.imageGenClearKey.checked;
  if (elements.imageGenClearKey.checked) {
    elements.imageGenApiKey.value = "";
  }
});

elements.imageGenCheck.addEventListener("click", async () => {
  setStatus(elements.imageGenStatus, "Checking provider...");
  elements.imageGenCheck.disabled = true;
  try {
    const result = await api("/api/image-gen/check", {
      image_gen: imageGenSettingsPayload(),
    });
    setStatus(elements.imageGenStatus, result.message);
  } catch (error) {
    setStatus(elements.imageGenStatus, error.message);
  } finally {
    elements.imageGenCheck.disabled = false;
  }
});

elements.settingsClose.addEventListener("click", () => {
  setStatus(elements.homeStatus, "");
  elements.settingsPanel.hidden = true;
  syncSettingsTheme();
  if (activeChatId) {
    elements.chatPanel.hidden = false;
  } else {
    void showHome();
  }
});

elements.settingsForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  elements.saveSettings.disabled = true;
  setStatus(elements.settingsStatus, "Saving...");
  try {
    if (!settingsModelIds.length || !settingsModelIds.includes(settingsDefaultModel)) {
      throw new Error("Add at least one saved model and choose a default.");
    }
    const mcpServers = JSON.parse(elements.mcpServers.value || "[]");
    const modelUsage = JSON.parse(elements.modelUsage.value || "{}");
    if (!modelUsage || typeof modelUsage !== "object" || Array.isArray(modelUsage)) {
      throw new Error("Model usage settings must be a JSON object.");
    }
    if (!Array.isArray(mcpServers)) {
      throw new Error("MCP server configuration must be a JSON array.");
    }
    for (const input of elements.savedModelsList.querySelectorAll("[data-model-temperature]")) {
      updateModelTemperature(
        modelUsage,
        input.dataset.modelTemperature,
        input.value,
        input.valueAsNumber,
      );
    }
    for (const input of elements.savedModelsList.querySelectorAll("[data-model-compaction-threshold]")) {
      updateModelCompactionThreshold(
        modelUsage,
        input.dataset.modelCompactionThreshold,
        input.value,
        input.valueAsNumber,
      );
    }
    elements.modelUsage.value = JSON.stringify(modelUsage, null, 2);
    for (const server of mcpServers) {
      const toggle = [...elements.mcpControls.querySelectorAll("[data-server-name]")]
        .find((checkbox) => checkbox.dataset.serverName === server.name);
      if (toggle) {
        server.enabled = toggle.checked;
      }
    }
    const skillStates = { ...currentSkillStates };
    for (const toggle of elements.skillsList.querySelectorAll("[data-skill-name]")) {
      skillStates[toggle.dataset.skillName] = toggle.checked;
    }
    const config = await api("/api/settings", {
      model: settingsDefaultModel,
      models: settingsModelIds,
      fast_model: elements.fastModel.value,
      brain_model: elements.brainModel.value,
      reasoning_effort: elements.reasoningEffort.value,
      fast_reasoning_effort: elements.fastReasoningEffort.value,
      ollama_host: elements.ollamaHost.value,
      image_gen: imageGenSettingsPayload(),
      mcp_servers: mcpServers,
      skill_states: skillStates,
      menu_icons: elements.menuIcons.checked,
      fenced_code_commands: elements.fencedCodeCommands.checked,
      max_autopilot_turns: Number(elements.maxAutopilotTurns?.value || 100),
      model_usage: modelUsage,
      mcp_lazy_loading: elements.mcpLazyLoading.checked,
      mcp_include_descriptions: elements.mcpIncludeDescriptions.checked,
    });
    currentSkillStates = skillStates;
    configuredModels = Array.isArray(config.models) ? [...config.models] : [...settingsModelIds];
    settingsModelIds = [...configuredModels];
    settingsDefaultModel = config.model || settingsDefaultModel;
    elements.fastModel.value = config.fast_model || "";
    elements.brainModel.value = config.brain_model || "";
    elements.reasoningEffort.value =
      config.default_reasoning_effort || config.reasoning_effort || "default";
    elements.fastReasoningEffort.value = config.fast_reasoning_effort || "off";
    updateReasoningEffort(config.reasoning_effort || elements.reasoningEffort.value);
    settingsModelUsage = config.model_usage || modelUsage;
    elements.modelUsage.value = JSON.stringify(settingsModelUsage, null, 2);
    renderSavedModels();
    setAlwaysMenuIcons(elements.menuIcons.checked);
    renderSkillControls(config.skills || []);
    configured = true;
    elements.statusLine.textContent = `${config.name} | ${settingsDefaultModel}`;
    setActiveChatModel(config.active_chat_model || settingsDefaultModel);
    elements.settingsToggle.hidden = false;
    elements.chatsToggle.hidden = false;
    elements.settingsPanel.hidden = true;
    syncSettingsTheme();
    elements.chatsPanel.hidden = true;
    elements.chatForm.hidden = readOnlyChat;
    if (activeChatId) {
      elements.homePanel.hidden = true;
      elements.chatPanel.hidden = false;
      setBusy(false);
      if (!readOnlyChat) elements.messageInput.focus();
    } else {
      await showHome();
    }
  } catch (error) {
    setStatus(elements.settingsStatus, error.message);
  } finally {
    elements.saveSettings.disabled = false;
  }
});

elements.addSavedModel.addEventListener("click", () => {
  const model = elements.savedModelId.value.trim();
  if (!model) {
    setStatus(elements.settingsStatus, "Enter a model ID to add.");
    elements.savedModelId.focus();
    return;
  }
  if (settingsModelIds.includes(model)) {
    setStatus(elements.settingsStatus, "That model is already saved.");
    elements.savedModelId.focus();
    return;
  }
  settingsModelIds.push(model);
  elements.savedModelId.value = "";
  setStatus(elements.settingsStatus, "");
  renderSavedModels();
  elements.savedModelId.focus();
});
elements.savedModelId.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    elements.addSavedModel.click();
  }
});
elements.savedModelsList.addEventListener("click", (event) => {
  const remove = event.target.closest("button[data-remove-model]");
  if (!remove || settingsModelIds.length <= 1) return;
  settingsModelIds = settingsModelIds.filter((model) => model !== remove.dataset.removeModel);
  if (settingsDefaultModel === remove.dataset.removeModel) {
    settingsDefaultModel = settingsModelIds[0];
  }
  renderSavedModels();
});

elements.mcpServers.addEventListener("input", () => renderMcpControls());
elements.refreshMcpControls.addEventListener("click", () => renderMcpControls());
elements.mcpControls.addEventListener("change", (event) => {
  const toggle = event.target.closest?.("[data-server-name]");
  if (!toggle) {
    return;
  }
  try {
    const servers = JSON.parse(elements.mcpServers.value || "[]");
    const server = servers.find((item) => item.name === toggle.dataset.serverName);
    if (server) {
      server.enabled = toggle.checked;
      elements.mcpServers.value = JSON.stringify(servers, null, 2);
    }
  } catch (error) {
    setStatus(elements.settingsStatus, `Invalid MCP server JSON: ${error.message}`);
  }
});
elements.skillsList.addEventListener("click", async (event) => {
  const edit = event.target.closest?.("[data-edit-skill]");
  if (edit) {
    await openSkillEditor(edit.dataset.editSkill);
    return;
  }
  const remove = event.target.closest?.("[data-delete-skill]");
  if (!remove) return;
  const name = remove.dataset.deleteSkill;
  if (!window.confirm(`Permanently delete "${name}"? Other files in its folder will be kept.`)) return;
  const draftStates = Object.fromEntries(
    [...elements.skillsList.querySelectorAll("[data-skill-name]")]
      .map((checkbox) => [checkbox.dataset.skillName, checkbox.checked]),
  );
  remove.disabled = true;
  try {
    const result = await api("/api/skills", { action: "delete", name });
    currentSkillStates = { ...result.skill_states };
    renderSkillControls(result.skills);
    for (const checkbox of elements.skillsList.querySelectorAll("[data-skill-name]")) {
      if (Object.hasOwn(draftStates, checkbox.dataset.skillName)) {
        checkbox.checked = draftStates[checkbox.dataset.skillName];
      }
    }
    if (editingSkillName === name) closeSkillEditor();
    setStatus(elements.skillsStatus, `Deleted ${name}.`);
  } catch (error) {
    setStatus(elements.skillsStatus, error.message);
    remove.disabled = false;
  }
});
elements.saveSkillEdit.addEventListener("click", async () => {
  if (!editingSkillName) {
    return;
  }
  elements.saveSkillEdit.disabled = true;
  setStatus(elements.skillsStatus, `Saving ${editingSkillName}...`);
  try {
    const result = await api("/api/skills", {
      action: "edit",
      name: editingSkillName,
      content: elements.skillEditorContent.value,
    });
    currentSkillStates = { ...result.skill_states };
    renderSkillControls(result.skills);
    closeSkillEditor();
    setStatus(elements.skillsStatus, "Skill saved and reloaded.");
  } catch (error) {
    setStatus(elements.skillsStatus, error.message);
  } finally {
    elements.saveSkillEdit.disabled = false;
  }
});
elements.cancelSkillEdit.addEventListener("click", () => {
  closeSkillEditor();
  setStatus(elements.skillsStatus, "Skill changes discarded.");
});
elements.createSkill.addEventListener("click", async () => {
  setStatus(elements.skillsStatus, "Creating skill...");
  try {
    const result = await api("/api/skills", {
      action: "create",
      name: elements.newSkillName.value,
      content: elements.newSkillContent.value,
    });
    currentSkillStates = { ...result.skill_states };
    renderSkillControls(result.skills);
    elements.newSkillName.value = "";
    elements.newSkillContent.value = "";
    setStatus(elements.skillsStatus, "Skill created and disabled. Enable it above, then save settings.");
  } catch (error) {
    setStatus(elements.skillsStatus, error.message);
  }
});
elements.reloadSkills.addEventListener("click", async () => {
  setStatus(elements.skillsStatus, "Reloading skills...");
  try {
    const result = await api("/api/skills", { action: "reload" });
    currentSkillStates = { ...result.skill_states };
    renderSkillControls(result.skills);
    setStatus(elements.skillsStatus, "Skills reloaded.");
  } catch (error) {
    setStatus(elements.skillsStatus, error.message);
  }
});

elements.chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = elements.messageInput.value.trim();
  if (!message || !configured || commandPending) {
    return;
  }
  const selectedSkillNames = [...selectedSkills.keys()];
  const localCommand = selectedSkillNames.length ? "" : message.toLowerCase();
  if (chatBusy && ["/settings", "/chats", "/new", "/home"].includes(localCommand)) {
    elements.messageInput.value = "";
    appendMessage({
      role: "system",
      content: "Local navigation commands are unavailable while a response is running.",
    });
    return;
  }
  const projectComposer = elements.chatForm.parentElement === elements.projectComposer;
  if (projectComposer || !elements.homePanel.hidden || !activeChatId) {
    try {
      showChatTranscript(await api("/api/chats", {
        action: "new",
        project_id: projectComposer ? activeWorkspaceProjectId : null,
        operating_mode: operatingMode,
      }));
      allowAllBeforeStartMode = null;
      selectedChatId = activeChatId;
    } catch (error) {
      setStatus(projectComposer ? elements.projectWorkspaceStatus : elements.homeStatus, error.message);
      return;
    }
  }
  const activeRun = chatBusy;
  const mode = activeRun ? event.submitter?.dataset.mode || "queue" : "normal";
  if (activeRun) {
    const chatId = activeChatId;
    elements.messageInput.value = "";
    clearSelectedSkills();
    try {
      const result = await api("/api/chat", {
        chat_id: chatId,
        message,
        mode,
        selected_skills: selectedSkillNames,
      });
      if (activeChatId !== chatId) return;
      renderQueue(result.queue, result.queue_revision);
      setStatus(
        elements.connectionStatus,
        mode === "steer" ? "Steering the active task." : "Message queued.",
      );
    } catch (error) {
      if (activeChatId === chatId && !elements.messageInput.value) {
        elements.messageInput.value = message;
      }
      appendMessage({ role: "system", content: error.message });
      setStatus(elements.connectionStatus, error.message);
    }
    return;
  }
  stopRequested = false;
  elements.messageInput.value = "";
  clearSelectedSkills();
  appendMessage({ role: "user", content: message });
  if (localCommand === "/help") {
    appendMessage({
      role: "system",
      content:
        "Commands:\n" +
        "/settings - edit and save assistant settings\n" +
        "/mcp [name on|off] - show or toggle an MCP server\n" +
        "/skills [name on|off|reload] - list or manage user skills\n" +
        "/home - return to the start screen\n" +
        "/exit - close LOA\n" +
        "Ask LOA to search the web when you need online information.",
    });
    return;
  }
  if (localCommand === "/chats") {
    await showChats();
    return;
  }
  if (localCommand === "/new") {
    await showHome();
    return;
  }
  if (localCommand === "/home") {
    try {
      await api("/api/chats", { action: "home" });
      await showHome();
    } catch (error) {
      appendMessage({ role: "system", content: error.message });
    }
    return;
  }
  if (localCommand === "/settings") {
    try {
      showSettings(await api("/api/config"), false);
    } catch (error) {
      appendMessage({ role: "system", content: error.message });
    }
    return;
  }
  if (localCommand === "/mcp" || localCommand.startsWith("/mcp ")) {
    try {
      const parts = message.trim().split(/\s+/);
      if (parts.length === 3 && ["on", "off"].includes(parts[2].toLowerCase())) {
        await api("/api/mcp", {
          name: parts[1],
          enabled: parts[2].toLowerCase() === "on",
        });
        appendMessage({ role: "system", content: `MCP server ${parts[1]} updated.` });
      } else if (parts.length === 1) {
        appendMessage({
          role: "system",
          content: "Manage MCP servers in Settings > MCP Servers.",
        });
      } else {
        appendMessage({ role: "system", content: "Usage: /mcp [name on|off]" });
      }
    } catch (error) {
      appendMessage({ role: "system", content: error.message });
    }
    return;
  }
  if (localCommand === "/skills" || localCommand.startsWith("/skills ")) {
    const parts = message.trim().split(/\s+/);
    try {
      let result;
      if (parts.length === 1) {
        result = await api("/api/skills", { action: "list" });
      } else if (parts.length === 2 && parts[1].toLowerCase() === "reload") {
        result = await api("/api/skills", { action: "reload" });
      } else if (parts.length === 3 && ["on", "off"].includes(parts[2].toLowerCase())) {
        result = await api("/api/skills", {
          action: "toggle",
          name: parts[1],
          enabled: parts[2].toLowerCase() === "on",
        });
      } else {
        appendMessage({ role: "system", content: "Usage: /skills [name on|off|reload]" });
        return;
      }
      const lines = (result.skills || []).map((skill) =>
        `${skill.name} ${skill.command}: ${skill.enabled ? "enabled" : "disabled"}`,
      );
      appendMessage({
        role: "system",
        content: lines.join("\n") || "No user skills installed.",
      });
    } catch (error) {
      appendMessage({ role: "system", content: error.message });
    }
    return;
  }
  if (["/exit", "/quit", "exit", "quit"].includes(localCommand)) {
    elements.logoutButton.click();
    return;
  }

  setBusy(true);
  setStatus(elements.connectionStatus, "");
  try {
    const attachments = [];
    if (selectedChatFiles.length > 12) {
      throw new Error("Attach no more than 12 files per message.");
    }
    for (const file of selectedChatFiles) {
      if (file.size > 8000000) {
        throw new Error(`${file.name} must be at most 8 MB.`);
      }
      const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
        reader.readAsDataURL(file);
      });
      const uploaded = await api("/api/files/upload", {
        filename: file.name,
        content_type: file.type,
        data: dataUrl.split(",")[1],
      });
      attachments.push({
        id: uploaded.id,
        filename: uploaded.filename,
        mime_type: uploaded.mime_type,
      });
    }
    if (stopRequested) return;
    const result = await api("/api/chat", {
      chat_id: activeChatId,
      message,
      attachments,
      selected_skills: selectedSkillNames,
    });
    clearChatFileSelection();
    if (result.chat_id) activeChatId = result.chat_id;
    void refreshHomeChats(true).catch((error) => setStatus(elements.homeStatus, error.message));
    if (stopRequested) await api("/api/break-loop", { chat_id: activeChatId });
    void pollSession(activeChatId);
  } catch (error) {
    clearImageGenerationProgress();
    appendMessage({ role: "system", content: error.message });
    setStatus(elements.connectionStatus, error.message);
    setBusy(false);
    void refreshHomeChats(true).catch((error) => setStatus(elements.homeStatus, error.message));
  }
});

elements.queueBar.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-queue-action]");
  const itemElement = button?.closest(".queue-item");
  if (!button || !itemElement) return;
  const id = itemElement.dataset.queueId;
  const chatId = activeChatId;
  const action = button.dataset.queueAction;
  const queued = queuedMessages.find((item) => item.id === id);
  if (!queued) return;

  if (action === "edit") {
    editingQueueId = id;
    const editor = document.createElement("textarea");
    editor.className = "queue-item-edit";
    editor.value = queued.message;
    const save = document.createElement("button");
    save.type = "button";
    save.className = "quiet-button";
    save.dataset.queueAction = "save";
    save.textContent = "Save";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "quiet-button";
    cancel.dataset.queueAction = "cancel";
    cancel.textContent = "Cancel";
    itemElement.replaceChildren(editor, save, cancel);
    editor.focus();
    return;
  }
  if (action === "cancel") {
    editingQueueId = null;
    renderQueue(queuedMessages, null, true);
    return;
  }

  button.disabled = true;
  try {
    const result = await api("/api/chat/queue", {
      chat_id: chatId,
      id,
      action: action === "save" ? "edit" : action,
      ...(action === "save"
        ? { message: itemElement.querySelector("textarea").value }
        : {}),
    });
    if (activeChatId !== chatId) return;
    if (action === "save") editingQueueId = null;
    if (action === "save" && result.queue_revision < queueRevision) {
      renderQueue(queuedMessages, null, true);
    } else {
      renderQueue(result.queue, result.queue_revision, action === "save");
    }
    if (result.running && !chatBusy) {
      commandPending = false;
      elements.commandControls.hidden = true;
      setBusy(true);
      void pollSession(chatId);
    }
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
  } finally {
    button.disabled = false;
  }
});

elements.resumeChat.addEventListener("click", async () => {
  elements.resumeChat.disabled = true;
  try {
    await api("/api/chat/resume", { chat_id: activeChatId });
    setBusy(true);
    setStatus(elements.connectionStatus, "Resuming task...");
  } catch (error) {
    setBusy(true, true);
    setStatus(elements.connectionStatus, error.message);
  } finally {
    elements.resumeChat.disabled = false;
  }
});

elements.messageInput.addEventListener("input", () => {
  dismissedSkillQuery = null;
  elements.messageInput.style.height = "auto";
  elements.messageInput.style.height = `${Math.min(elements.messageInput.scrollHeight, 180)}px`;
  renderSkillAutocomplete();
});

elements.messageInput.addEventListener("click", renderSkillAutocomplete);
elements.messageInput.addEventListener("keyup", renderSkillAutocomplete);
elements.messageInput.addEventListener("keydown", (event) => {
  const suggestions = [...elements.skillAutocomplete.querySelectorAll(".skill-autocomplete-item")];
  if (event.key === "Escape" && suggestions.length) {
    dismissedSkillQuery = skillAutocompleteContext()?.key || null;
    renderSkillAutocomplete();
    event.preventDefault();
    return;
  }
  if (!suggestions.length) return;
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    activeSkillSuggestion = (activeSkillSuggestion
      + (event.key === "ArrowDown" ? 1 : suggestions.length - 1)) % suggestions.length;
    renderSkillAutocomplete();
  } else if (event.key === "Enter" || event.key === "Tab") {
    const context = skillAutocompleteContext();
    const matches = context
      ? currentSkillCommands.filter((item) =>
        item.command.toLocaleLowerCase().startsWith(`/${context.query}`),
      )
      : [];
    const selected = matches[activeSkillSuggestion];
    if (selected) {
      event.preventDefault();
      acceptSkillSuggestion(selected);
    }
  }
});

async function respondToCommand(approved) {
  if (approvalInFlight || stopRequested) return;
  approvalInFlight = true;
  elements.commandControls.hidden = true;
  commandPending = false;
  displayedPendingAction = "";
  setBusy(true);
  setStatus(elements.connectionStatus, approved ? "Running action..." : "Cancelling action...");
  try {
    if (pendingSubagentApprovalId) {
      await api("/api/subagents", {
        subagent_id: pendingSubagentApprovalId,
        operation: approved ? "approve" : "reject",
      });
      pendingSubagentApprovalId = null;
      displayedPendingAction = "";
    } else {
      await api("/api/approve", {
        chat_id: activeChatId,
        decision: approved ? "approve" : "cancel",
      });
    }
    if (!stopRequested) void pollSession(activeChatId);
  } catch (error) {
    if (stopRequested) return;
    clearImageGenerationProgress();
    setStatus(elements.connectionStatus, error.message);
    commandPending = true;
    elements.commandControls.hidden = false;
    setBusy(false);
  } finally {
    approvalInFlight = false;
  }
}

elements.approveCommand.addEventListener("click", () => respondToCommand(true));
elements.cancelCommand.addEventListener("click", () => respondToCommand(false));

elements.breakLoopButton.addEventListener("click", async () => {
  stopRequested = true;
  sessionPollGeneration += 1;
  elements.breakLoopButton.disabled = true;
  setStatus(elements.connectionStatus, "Stopping...");
  try {
    await api("/api/break-loop", { chat_id: activeChatId });
    commandPending = false;
    elements.commandControls.hidden = true;
    setBusy(true);
    void pollSession(activeChatId);
  } catch (error) {
    setStatus(elements.connectionStatus, error.message);
    stopRequested = false;
    if (chatBusy) void pollSession(activeChatId);
  } finally {
    setBreakLoopVisible(chatBusy || commandPending);
  }
});

elements.chatForm.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    elements.chatForm.requestSubmit();
  }
});

elements.logoutButton.addEventListener("click", async () => {
  try {
    await api("/auth/logout", {});
  } catch (error) {
    setStatus(elements.connectionStatus, `Sign out failed: ${error.message}`);
  } finally {
    authenticated = false;
    configured = false;
    commandPending = false;
    activeChatId = null;
    elements.messages.replaceChildren();
    elements.loginPanel.hidden = false;
    elements.workspaceSidebar.hidden = true;
    elements.homePanel.hidden = true;
    elements.projectsPanel.hidden = true;
    elements.chatPanel.hidden = true;
    elements.settingsPanel.hidden = true;
    syncSettingsTheme();
    elements.chatsPanel.hidden = true;
    elements.chatForm.hidden = true;
    elements.settingsToggle.hidden = true;
    elements.chatsToggle.hidden = true;
    elements.logoutButton.hidden = true;
    setBusy(true);
    if (!elements.connectionStatus.textContent.startsWith("Sign out failed:")) {
      setStatus(elements.loginStatus, "You have signed out.");
    }
  }
});


// --- Cryptex patch management -------------------------------------------------

const PATCH_COMPATIBILITY_LABELS = {
  compatible: "compatible",
  binary_mismatch: "binary mismatch",
  invalid: "invalid manifest",
  unknown: "compatibility unknown",
};

// Named separately so the projects tab keeps its activate-free contract.
const PATCH_ACTION_ACTIVATE = "activate";

const PATCH_STATE_LABELS = {
  none: "no patch configured",
  active: "active and confirmed",
  probation: "pending boot confirmation",
  disabled: "disabled",
  invalid: "invalid",
  incompatible: "incompatible with this binary",
};

function patchStateLabel(state) {
  return PATCH_STATE_LABELS[state] || state || "unknown";
}

function patchBadge(text, variant) {
  const badge = document.createElement("span");
  badge.className = `patch-badge${variant ? ` ${variant}` : ""}`;
  badge.textContent = text;
  return badge;
}

function patchActionButton(label, onClick, { danger = false } = {}) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `quiet-button${danger ? " danger-button" : ""}`;
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

function renderPatchBanner(report) {
  const banner = elements.patchBanner;
  banner.classList.remove("is-error", "is-warning", "is-ok");
  const state = report.state || "none";
  let title = "";
  let detail = "";
  let meta = "";
  let variant = "";

  if (report.disabled_reason) {
    variant = "is-error";
    title = `Patch deactivated: ${report.disabled_reason}`;
    detail = report.disabled_detail || "";
    meta = report.patch_id
      ? `patch ${report.patch_id}${report.disabled_at ? ` · ${report.disabled_at}` : ""}`
      : "";
  } else if (report.boot_reason && report.boot_reason !== "dev_mode") {
    variant = "is-error";
    title = `Overlay not applied: ${report.boot_reason}`;
    detail = report.boot_detail || "";
  } else if (state === "probation") {
    variant = "is-warning";
    title = "Patch pending boot confirmation";
    detail =
      "If the next start does not complete cleanly, the overlay is disabled automatically.";
    meta = `patch ${report.patch_id} · attempt ${report.boot_attempts}`;
  } else if (report.dev_mode) {
    variant = "is-warning";
    title = "Development mode";
    detail =
      "Running from source, so the overlay stays inactive. Set LOA_CRYPTEX_DEV=1 to test a patch against the sources.";
  } else if (state === "active") {
    variant = "is-ok";
    title = "Patch active";
    detail = "The overlay is loaded and its hashes matched the running binary.";
    meta = `patch ${report.patch_id}${report.confirmed_at ? ` · confirmed ${report.confirmed_at}` : ""}`;
  }

  if (!title) {
    banner.hidden = true;
    elements.patchBannerTitle.textContent = "";
    elements.patchBannerDetail.textContent = "";
    elements.patchBannerMeta.textContent = "";
    return;
  }

  banner.hidden = false;
  if (variant) banner.classList.add(variant);
  elements.patchBannerTitle.textContent = title;
  elements.patchBannerDetail.textContent = detail;
  elements.patchBannerMeta.textContent = meta;
  elements.patchBannerMeta.hidden = !meta;
}

function patchRow(entry, actions) {
  const row = document.createElement("div");
  row.className = "extension-toggle patch-row";
  row.dataset.patchId = entry.patch_id;

  const main = document.createElement("div");
  main.className = "patch-row-main";
  const name = document.createElement("strong");
  name.textContent = entry.patch_id;
  main.append(name);
  if (entry.description) {
    const description = document.createElement("small");
    description.textContent = entry.description;
    main.append(description);
  }
  const facts = [];
  if (entry.installed) facts.push(`${entry.file_count} file(s)`);
  if (entry.source_id) facts.push(`source ${entry.source_id}`);
  if (entry.created_at) facts.push(entry.created_at);
  if (entry.error) facts.push(entry.error);
  if (facts.length) {
    const detail = document.createElement("small");
    detail.textContent = facts.join(" · ");
    main.append(detail);
  }

  const badges = document.createElement("div");
  badges.className = "patch-row-actions";
  const compatibility = entry.compatibility || "unknown";
  badges.append(
    patchBadge(
      PATCH_COMPATIBILITY_LABELS[compatibility] || compatibility,
      compatibility === "compatible"
        ? "is-installed"
        : compatibility === "binary_mismatch" || compatibility === "invalid"
          ? "is-incompatible"
          : "",
    ),
  );
  if (entry.installed) badges.append(patchBadge("installed", "is-installed"));
  if (entry.active) badges.append(patchBadge("active", "is-active"));

  row.append(main, badges, actions);
  return row;
}

async function patchRequest(payload, message) {
  setStatus(elements.patchStatus, message || "Working...");
  try {
    const result = await api("/api/patches", payload);
    renderPatches(result);
    setStatus(elements.patchStatus, "");
    return result;
  } catch (error) {
    setStatus(elements.patchStatus, error.message);
    return null;
  }
}

function renderPatchLists(report) {
  const patches = Array.isArray(report.patches) ? report.patches : [];
  const installed = patches.filter((entry) => entry.installed);
  const available = patches.filter((entry) => !entry.installed);

  elements.patchInstalledList.replaceChildren();
  if (!installed.length) {
    const empty = document.createElement("p");
    empty.className = "patch-empty";
    empty.textContent = "No patches installed.";
    elements.patchInstalledList.append(empty);
  }
  const installedHashes = JSON.parse(localStorage.getItem("loa_installed_patch_sha") || "{}");
  for (const entry of installed) {
    const actions = document.createElement("div");
    actions.className = "patch-row-actions";
    if (entry.archive_sha256 && !installedHashes[entry.patch_id]) {
      installedHashes[entry.patch_id] = entry.archive_sha256;
      localStorage.setItem("loa_installed_patch_sha", JSON.stringify(installedHashes));
    }
    const knownSha = installedHashes[entry.patch_id];
    const hasUpdate = Boolean(
      entry.source_id
      && entry.archive_sha256
      && knownSha
      && entry.archive_sha256 !== knownSha
    );
    if (hasUpdate) {
      const updateBtn = patchActionButton("Update & Restart", async () => {
        if (!window.confirm(`Update ${entry.patch_id} to the latest version and restart LOA?`)) return;
        setStatus(elements.patchStatus, `Installing update for ${entry.patch_id}...`);
        updateBtn.disabled = true;
        try {
          await api("/api/patches", {
            action: "install",
            source_id: entry.source_id,
            patch_id: entry.patch_id,
            force: true,
          });
          installedHashes[entry.patch_id] = entry.archive_sha256;
          localStorage.setItem("loa_installed_patch_sha", JSON.stringify(installedHashes));
          await api("/api/patches", {
            action: PATCH_ACTION_ACTIVATE,
            patch_id: entry.patch_id,
          });
          setStatus(elements.patchStatus, "Update installed. Restarting LOA service...");
          await api("/api/patches", { action: "restart_service" });
          setStatus(elements.patchStatus, "Restarting... reloading page shortly.");
          setTimeout(() => window.location.reload(), 2500);
        } catch (error) {
          setStatus(elements.patchStatus, error.message);
          updateBtn.disabled = false;
        }
      });
      updateBtn.classList.add("patch-update-btn");
      actions.append(updateBtn);
    }
    if (entry.active) {
      actions.append(
        patchActionButton("Deactivate", () =>
          void patchRequest({ action: "deactivate" }, "Deactivating patch..."),
        ),
      );
    } else {
      actions.append(
        patchActionButton("Activate", () =>
          void patchRequest(
            { action: PATCH_ACTION_ACTIVATE, patch_id: entry.patch_id },
            `Activating ${entry.patch_id}...`,
          ),
        ),
      );
    }
    actions.append(
      patchActionButton(
        "Delete",
        async () => {
          if (!window.confirm(`Delete patch ${entry.patch_id} from disk?`)) return;
          const res = await patchRequest(
            { action: "delete", patch_id: entry.patch_id },
            `Deleting ${entry.patch_id}...`,
          );
          if (res && window.confirm("Patch deleted. Restart LOA service now to unload patched files?")) {
            try {
              await api("/api/patches", { action: "restart_service" });
              setStatus(elements.patchStatus, "Restarting... reloading page shortly.");
              setTimeout(() => window.location.reload(), 2500);
            } catch (error) {
              setStatus(elements.patchStatus, error.message);
            }
          }
        },
        { danger: true },
      ),
    );
    elements.patchInstalledList.append(patchRow(entry, actions));
  }

  elements.patchAvailableList.replaceChildren();
  if (!available.length) {
    const empty = document.createElement("p");
    empty.className = "patch-empty";
    empty.textContent = "No patches offered by the configured sources.";
    elements.patchAvailableList.append(empty);
  }
  for (const entry of available) {
    const actions = document.createElement("div");
    actions.className = "patch-row-actions";
    if (entry.source_id) {
      actions.append(
        patchActionButton("Install", () =>
          void patchRequest(
            {
              action: "install",
              source_id: entry.source_id,
              patch_id: entry.patch_id,
            },
            `Installing ${entry.patch_id}...`,
          ),
        ),
      );
    }
    elements.patchAvailableList.append(patchRow(entry, actions));
  }
}

function renderPatchSources(report) {
  const sources = Array.isArray(report.sources) ? report.sources : [];
  const errors = new Map(
    (report.source_errors || []).map((failure) => [failure.source_id, failure.detail]),
  );
  elements.patchSourceList.replaceChildren();
  if (!sources.length) {
    const empty = document.createElement("p");
    empty.className = "patch-empty";
    empty.textContent = "No patch sources configured.";
    elements.patchSourceList.append(empty);
    return;
  }
  for (const source of sources) {
    const row = document.createElement("div");
    row.className = "extension-toggle patch-source-row";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = source.enabled !== false;
    checkbox.setAttribute("aria-label", `Enable source ${source.id}`);
    checkbox.addEventListener("change", () => {
      void patchRequest(
        { action: "toggle_source", source_id: source.id, enabled: checkbox.checked },
        `Updating ${source.id}...`,
      );
    });

    const label = document.createElement("strong");
    label.textContent = source.id;
    const location = document.createElement("code");
    location.textContent = source.location;

    const availability = patchBadge(
      source.available === false ? "unavailable" : "available",
      source.available === false ? "is-incompatible" : "is-installed",
    );

    const remove = patchActionButton(
      "Remove",
      () => {
        if (!window.confirm(`Remove source ${source.id}?`)) return;
        void patchRequest(
          { action: "remove_source", source_id: source.id },
          `Removing ${source.id}...`,
        );
      },
      { danger: true },
    );

    row.append(checkbox, label, patchBadge(source.type, ""), location, availability);
    const failure = errors.get(source.id);
    if (failure) {
      const error = document.createElement("small");
      error.textContent = failure;
      row.append(error);
    }
    row.append(remove);
    elements.patchSourceList.append(row);
  }
}

function patchRestartNeeded(report) {
  const state = report.state || "none";
  if (!report.patch_id) return false;
  const desired = state === "active" || state === "probation";
  return desired !== Boolean(report.overlay_active);
}

function renderPatches(report) {
  if (!report || typeof report !== "object") return;
  elements.patchState.textContent = patchStateLabel(report.state);
  elements.patchActiveId.textContent = report.patch_id || "none";
  elements.patchOverlay.textContent = report.overlay_active ? "yes" : "no";
  elements.patchBinarySha.textContent = report.binary_sha256
    ? report.binary_sha256.slice(0, 16)
    : "unavailable";
  elements.patchBinarySha.title = report.binary_path || "";
  renderPatchBanner(report);
  renderPatchLists(report);
  renderPatchSources(report);
  elements.patchRestartHint.hidden = !patchRestartNeeded(report);
}

async function refreshPatches() {
  if (!configured) return;
  try {
    const report = await api("/api/patches");
    renderPatches(report);
  } catch (error) {
    setStatus(elements.patchStatus, `Could not load patch status: ${error.message}`);
  }
}

elements.patchRefresh.addEventListener("click", () => {
  void refreshPatches();
});

elements.patchAddSource.addEventListener("click", async () => {
  const location = elements.patchSourceLocation.value.trim();
  if (!location) {
    setStatus(elements.patchStatus, "Enter a folder path or an https index URL.");
    return;
  }
  const result = await patchRequest(
    {
      action: "add_source",
      location,
      source_type: elements.patchSourceType.value,
    },
    "Adding source...",
  );
  if (result) elements.patchSourceLocation.value = "";
});

elements.patchSourceLocation.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    elements.patchAddSource.click();
  }
});

elements.patchRestartService.addEventListener("click", async () => {
  if (!window.confirm("Restart the LOA background service now?")) return;
  setStatus(elements.patchStatus, "Restarting LOA service...");
  elements.patchRestartService.disabled = true;
  try {
    const result = await api("/api/patches", { action: "restart_service" });
    setStatus(elements.patchStatus, result.message || "Restart requested.");
  } catch (error) {
    setStatus(elements.patchStatus, error.message);
  } finally {
    elements.patchRestartService.disabled = false;
  }
});

loadApplication();

/* Beta Flag & SVG Theme Toggle */
(() => {
  const STORAGE_KEY = "loa_cryptex_theme";
  const root = document.documentElement;
  const SUN_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path></svg>';
  const MOON_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>';

  const applyTheme = (theme) => {
    const isLight = theme === "light";
    root.classList.toggle("loa-light-theme", isLight);
    document.querySelector('meta[name="color-scheme"]')?.setAttribute(
      "content",
      isLight ? "light" : "dark",
    );
    const btn = document.getElementById("cryptex-theme-toggle");
    if (btn) {
      btn.innerHTML = isLight ? MOON_SVG : SUN_SVG;
      btn.title = isLight ? "Switch to Dark Mode" : "Switch to Light Mode";
      btn.setAttribute("aria-label", btn.title);
    }
  };

  const mountToggle = () => {
    const actions = document.querySelector(".sidebar-header-actions");
    if (!actions || document.getElementById("cryptex-theme-toggle")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "cryptex-theme-toggle";
    btn.className = "sidebar-icon-button quiet-button";
    btn.addEventListener("click", () => {
      const next = root.classList.contains("loa-light-theme") ? "dark" : "light";
      localStorage.setItem(STORAGE_KEY, next);
      applyTheme(next);
    });
    actions.insertBefore(btn, actions.firstChild);
    applyTheme(localStorage.getItem(STORAGE_KEY) || "dark");
  };

  const checkBetaFlag = async () => {
    try {
      const report = await api("/api/patches");
      const patches = Array.isArray(report.patches) ? report.patches : [];
      const instBeta = patches.find((p) => p.patch_id === "beta" && p.installed);
      const hasBeta = (
        report.overlay_active === true
        && report.patch_id === "beta"
        && (report.state === "active" || report.state === "probation")
      );
      const installedHashes = JSON.parse(localStorage.getItem("loa_installed_patch_sha") || "{}");
      if (instBeta?.archive_sha256 && !installedHashes.beta) {
        installedHashes.beta = instBeta.archive_sha256;
        localStorage.setItem("loa_installed_patch_sha", JSON.stringify(installedHashes));
      }
      const betaUpdate = Boolean(
        hasBeta && instBeta?.archive_sha256 && installedHashes.beta && instBeta.archive_sha256 !== installedHashes.beta
      );
      const flag = document.getElementById("cryptex-beta-flag");
      if (flag) {
        flag.hidden = !hasBeta;
        flag.classList.toggle("has-update", betaUpdate);
        flag.textContent = betaUpdate ? "BETA · UPDATE" : "BETA";
        flag.title = betaUpdate ? "Beta patch update available — click to open Patches" : "Beta patch active";
        flag.onclick = betaUpdate ? () => { void openSettingsSection("patches"); } : null;
      }
    } catch {}
  };

  applyTheme(localStorage.getItem(STORAGE_KEY) || "dark");
  mountToggle();
  void checkBetaFlag();
  setTimeout(() => { void checkBetaFlag(); }, 1500);
})();

/* Beta: Auto-collapse tall code blocks */
setInterval(() => { document.querySelectorAll(".code-block pre:not([data-fit])").forEach(el => { el.dataset.fit = "1"; if (el.scrollHeight > 360) { el.style.maxHeight = "220px"; el.title = "Click to expand"; el.onclick = () => { el.style.maxHeight = el.style.maxHeight === "none" ? "220px" : "none"; }; } }); }, 800);


/* Beta: Live token estimator */
(() => { const tag = document.createElement("span"); tag.style.cssText = "color:var(--muted);font:11px var(--mono);"; elements.chatControls?.prepend(tag); elements.messageInput?.addEventListener("input", () => { const len = elements.messageInput.value.trim().length; tag.textContent = len ? `~${Math.ceil(len/4)} tok` : ""; }); })();

/* Beta: Esc closes open panels */
document.addEventListener("keydown", e => { if (e.key === "Escape" && !elements.settingsPanel.hidden) elements.settingsClose.click(); });

/* Spotlight Search Logic */
(() => {
  const box = document.getElementById("cryptex-spotlight");
  const inp = document.getElementById("cryptex-spotlight-input");
  const res = document.getElementById("cryptex-spotlight-results");
  if (!box || !inp || !res) return;
  let idx = 0, items = [];

  const render = (q = "") => {
    const query = q.trim().toLocaleLowerCase();
    const pMap = new Map((projectEntries || []).map(x => [x.id, x.name]));
    const projs = (projectEntries || []).filter(x => !query || `${x.name} ${x.description || ""}`.toLocaleLowerCase().includes(query)).slice(0, 5).map(x => ({ kind: "project", id: x.id, title: x.name, sub: x.description || x.directory || "Project", badge: "Project" }));
    const chats = (savedChatEntries || []).filter(c => !query || `${c.title || ""} ${c.summary || ""} ${pMap.get(c.project_id) || ""}`.toLocaleLowerCase().includes(query)).slice(0, 25).map(c => ({ kind: "chat", id: c.id, title: c.title || "Untitled", sub: c.summary || "", badge: c.project_id ? (pMap.get(c.project_id) || "Project") : "" }));
    items = [...projs, ...chats];
    res.replaceChildren();
    items.forEach((it, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `cryptex-spotlight-item${i === idx ? " is-selected" : ""}`;
      b.innerHTML = `<span class="cryptex-spotlight-item-main"><span class="cryptex-spotlight-item-title"></span><span class="cryptex-spotlight-item-sub"></span></span>${it.badge ? `<span class="cryptex-spotlight-badge"></span>` : ""}`;
      b.querySelector(".cryptex-spotlight-item-title").textContent = it.title;
      b.querySelector(".cryptex-spotlight-item-sub").textContent = it.sub;
      if (it.badge) b.querySelector(".cryptex-spotlight-badge").textContent = it.badge;
      b.onclick = () => openItem(it);
      res.append(b);
    });
  };

  const openItem = async (it) => {
    closeBox();
    if (it.kind === "project") await showProjectWorkspace(it.id);
    else showChatTranscript(await api("/api/chats", { action: "open", chat_id: it.id }));
  };

  const closeBox = () => { box.classList.remove("is-open"); box.setAttribute("aria-hidden", "true"); };
  const openBox = async () => {
    if (!authenticated || !configured) return;
    idx = 0; box.classList.add("is-open"); box.setAttribute("aria-hidden", "false"); inp.value = ""; render(""); requestAnimationFrame(() => inp.focus());
    await Promise.allSettled([refreshHomeChats(true), refreshProjectData()]);
    if (box.classList.contains("is-open")) render(inp.value);
  };

  box.addEventListener("click", e => { if (e.target === box) closeBox(); });
  inp.addEventListener("input", () => { idx = 0; render(inp.value); });
  inp.addEventListener("keydown", e => {
    if (e.key === "Escape") closeBox();
    else if (e.key === "ArrowDown" && items.length) { e.preventDefault(); idx = (idx + 1) % items.length; render(inp.value); }
    else if (e.key === "ArrowUp" && items.length) { e.preventDefault(); idx = (idx - 1 + items.length) % items.length; render(inp.value); }
    else if (e.key === "Enter" && items[idx]) { e.preventDefault(); void openItem(items[idx]); }
  });

  elements.sidebarSearchToggle?.addEventListener("click", e => { e.preventDefault(); e.stopImmediatePropagation(); void openBox(); }, true);
  document.addEventListener("keydown", e => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); !box.classList.contains("is-open") ? void openBox() : closeBox(); } });
})();

/* Beta: Floating scroll-to-bottom button */
(() => {
  if (!elements.chatPanel || !elements.messages) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.id = "cryptex-scroll-bottom";
  btn.className = "cryptex-scroll-bottom";
  btn.hidden = true;
  btn.title = "Scroll to bottom";
  btn.setAttribute("aria-label", "Scroll to bottom");
  btn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6"></path></svg>';
  btn.addEventListener("click", () => {
    userScrolledUp = false; elements.messages.scrollTo({ top: elements.messages.scrollHeight, behavior: "smooth" });
  });
  elements.chatPanel.style.position = "relative";
  elements.chatPanel.append(btn);

  const syncScrollBtn = () => {
    const distance = elements.messages.scrollHeight - elements.messages.scrollTop - elements.messages.clientHeight;
    btn.hidden = distance <= 160;
  };
  elements.messages.addEventListener("scroll", syncScrollBtn, { passive: true });
})();

/* Cryptex Mod: Track manual open & scroll inside thinking/tool blocks */
elements.messages?.addEventListener("click", (event) => {
  const summary = event.target.closest?.("details.tool-round > summary, details.tool-step > summary");
  const details = summary?.parentElement;
  if (!details) return;
  requestAnimationFrame(() => {
    details.dataset.userOpened = details.open ? "1" : "0";
  });
});

const settingsRestartBtn = document.querySelector("#settings-restart-service");
const settingsStopBtn = document.querySelector("#settings-stop-service");
const settingsServiceStatus = document.querySelector("#settings-service-status");

async function triggerServiceAction(action, confirmText, pendingText) {
  if (!window.confirm(confirmText)) return;
  settingsRestartBtn.disabled = true;
  settingsStopBtn.disabled = true;
  settingsServiceStatus.hidden = false;
  settingsServiceStatus.textContent = pendingText;

  try {
    const result = await api("/api/patches", { action });
    settingsServiceStatus.textContent = result.message || "Done.";
  } catch (error) {
    if (action === "stop_service") {
      settingsServiceStatus.textContent = "LOA service stopped. Close this tab or start LOA again via terminal.";
    } else {
      settingsServiceStatus.textContent = error.message || "Action failed.";
    }
  } finally {
    settingsRestartBtn.disabled = false;
    settingsStopBtn.disabled = false;
  }
}

settingsRestartBtn?.addEventListener("click", () =>
  triggerServiceAction("restart_service", "Restart the LOA background service now?", "Restarting LOA service...")
);

settingsStopBtn?.addEventListener("click", () =>
  triggerServiceAction("stop_service", "Stop the LOA background service? The WebUI will become unreachable.", "Stopping LOA service...")
);

/* Cryptex Feature: Pin toggle inside Brain Entry Dialog */
(() => {
  const dialog = elements.brainEntryDialog;
  const saveBtn = elements.brainEntrySave;
  if (!dialog || !saveBtn || document.getElementById("brain-entry-pinned")) return;

  const wrap = document.createElement("label");
  wrap.className = "menu-icons-option";
  wrap.style.marginTop = "4px";
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.id = "brain-entry-pinned";
  const text = document.createElement("span");
  text.textContent = "Pin memory (always include in system prompt)";
  wrap.append(checkbox, text);
  saveBtn.parentElement.parentElement.insertBefore(wrap, saveBtn.parentElement);

  const origFetch = window.fetch;
  window.fetch = async function(resource, init) {
    const url = typeof resource === "string" ? resource : resource?.url || "";
    if (url.startsWith("/api/brain") && init?.method === "POST" && init?.body) {
      try {
        const body = JSON.parse(init.body);
        if (body.action === "update" && body.id === activeBrainEntryId) {
          body.pinned = checkbox.checked;
          init = { ...init, body: JSON.stringify(body) };
        }
      } catch {}
    }
    const res = await origFetch.apply(this, arguments);
    if (url.startsWith("/api/brain?id=") && res.ok) {
      res.clone().json().then((data) => {
        if (data?.entry) checkbox.checked = Boolean(data.entry.pinned);
      }).catch(() => {});
    }
    return res;
  };
})();
