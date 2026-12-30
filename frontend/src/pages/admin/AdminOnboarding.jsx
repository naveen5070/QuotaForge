import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  CheckCircle2,
  Circle,
  Cpu,
  FolderKanban,
  KeyRound,
  MailPlus,
  Rocket,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { apiFetch } from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { LoadingState } from "../../components/UiPrimitives";

export function AdminOnboarding() {
  const { user, devInboxEnabled, refreshMe } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [state, setState] = useState(null);
  const [programs, setPrograms] = useState([]);
  const [catalogModels, setCatalogModels] = useState([]);
  const [loading, setLoading] = useState(true);
  const initialStepParam = Number(searchParams.get("step") || 0);
  const [activeStep, setActiveStepState] = useState(
    initialStepParam >= 1 && initialStepParam <= 6 ? initialStepParam : 1
  );
  const [stepInitialized, setStepInitialized] = useState(initialStepParam >= 1 && initialStepParam <= 6);
  const setActiveStep = (step) => {
    setActiveStepState(step);
    setSearchParams({ step: String(step) }, { replace: true });
  };
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");

  // Step 1
  const [orgName, setOrgName] = useState("");
  const [intendedUse, setIntendedUse] = useState("hackathon");
  const [expectedParticipants, setExpectedParticipants] = useState(50);
  const [timezone, setTimezone] = useState("UTC");

  // Step 2 & 3
  const [operatingMode, setOperatingMode] = useState("simulated");
  const [geminiKey, setGeminiKey] = useState("");
  const [defaultModel, setDefaultModel] = useState("gemini-2.5-flash");

  // Step 4
  const [progName, setProgName] = useState("Hackathon Cohort 1");
  const [progDesc, setProgDesc] = useState("Scoped AI access for event participants.");
  const [totalBudget, setTotalBudget] = useState(25);
  const [dailyBudget, setDailyBudget] = useState(10);
  const [defaultParticipantBudget, setDefaultParticipantBudget] = useState(2.5);

  // Step 5
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteProgramId, setInviteProgramId] = useState("");
  const [inviteBudget, setInviteBudget] = useState(2.5);
  const [lastInviteUrl, setLastInviteUrl] = useState("");

  const loadOnboarding = async () => {
    setLoading(true);
    try {
      const [ob, progRes, modelsRes] = await Promise.all([
        apiFetch("/api/admin/onboarding"),
        apiFetch("/api/admin/programs"),
        apiFetch("/api/admin/models"),
      ]);
      const progList = Array.isArray(progRes) ? progRes : progRes.items || [];
      setState(ob);
      setPrograms(progList);
      setCatalogModels(modelsRes?.items || []);
      setOrgName(ob.organization.name || "");
      setIntendedUse(ob.organization.intended_use || "hackathon");
      setExpectedParticipants(ob.organization.expected_participants || 50);
      setTimezone(ob.organization.timezone || "UTC");
      setOperatingMode(ob.organization.operating_mode || "simulated");
      if (!stepInitialized && ob.organization.onboarding_step >= 1 && ob.organization.onboarding_step <= 6) {
        setActiveStepState(ob.organization.onboarding_step);
        setStepInitialized(true);
      }
      if (progList.length > 0 && !inviteProgramId) {
        setInviteProgramId(String(progList[0].id));
      }
    } catch (err) {
      setError(err.message || "Failed to load onboarding state.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOnboarding();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const runAction = async (fn, successMsg, nextStep) => {
    setError("");
    setFeedback("");
    try {
      await fn();
      setFeedback(successMsg);
      await loadOnboarding();
      await refreshMe();
      if (nextStep) setActiveStep(nextStep);
    } catch (err) {
      setError(err.message || "Action failed.");
    }
  };

  if (loading && !state) {
    return <LoadingState message="Loading onboarding wizard..." />;
  }
  const simModelIds = catalogModels.filter((m) => m.provider === "demo" && m.is_enabled).map((m) => m.model_id);

  const rawChecklist = state?.checklist || {};
  const checklist = [
    { key: "org_profile_done", label: "Organization profile", completed: Boolean(rawChecklist.org_profile_done), required: true },
    { key: "mode_selected", label: "Operating mode", completed: Boolean(rawChecklist.mode_selected), required: true },
    { key: "provider_ready", label: "Provider configuration", completed: Boolean(rawChecklist.provider_ready), required: true },
    { key: "program_created", label: "Create first program", completed: Boolean(rawChecklist.program_created), required: true },
    { key: "participant_invited", label: "Invite participants", completed: Boolean(rawChecklist.participant_invited), required: false },
    { key: "first_request_done", label: "First API request", completed: Boolean(rawChecklist.first_request_done), required: false },
  ];
  const providerCred = state?.provider_credential;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900 dark:text-white">
            Organization Onboarding
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Configure your isolated workspace, choose an operating mode, launch a program, and
            invite participants.
          </p>
        </div>
        {state?.organization?.onboarding_completed && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 px-3 py-1 text-xs font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Onboarding Completed
          </span>
        )}
      </div>

      {!user?.email_verified && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          Your email address is not yet verified. Check your inbox
          {devInboxEnabled ? (
            <>
              {" "}(or{" "}
              <Link to="/dev-inbox" className="font-semibold underline">
                local test inbox
              </Link>
              )
            </>
          ) : null}{" "}
          or{" "}
          <button
            type="button"
            onClick={() =>
              runAction(
                () => apiFetch("/api/auth/resend-verification", { method: "POST" }),
                "Verification email sent."
              )
            }
            className="font-semibold underline"
          >
            resend verification email
          </button>
          .
        </div>
      )}

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}
      {feedback && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300">
          {feedback}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left Checklist */}
        <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Setup Checklist
          </h2>
          <div className="mt-3 space-y-2">
            {checklist.map((item, idx) => {
              const stepNum = Math.min(idx + 1, 6);
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setActiveStep(stepNum)}
                  className={`flex w-full items-center justify-between rounded-md px-3 py-2 text-left text-xs transition-colors ${
                    activeStep === stepNum
                      ? "bg-emerald-50 font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                      : "hover:bg-slate-50 dark:hover:bg-slate-800"
                  }`}
                >
                  <span className="flex items-center gap-2">
                    {item.completed ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <Circle className="h-4 w-4 text-slate-300" />
                    )}
                    <span>{item.label}</span>
                  </span>
                  {item.required && !item.completed && (
                    <span className="text-[10px] font-medium text-amber-600">Required</span>
                  )}
                </button>
              );
            })}
          </div>
          <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
            <button
              type="button"
              onClick={() =>
                runAction(
                  () => apiFetch("/api/admin/onboarding/complete", { method: "POST" }),
                  "Onboarding marked complete!"
                )
              }
              className="w-full rounded-md bg-navy-900 px-3 py-2 text-xs font-semibold text-white hover:bg-navy-800 dark:bg-emerald-600 dark:hover:bg-emerald-700"
            >
              Finish Onboarding
            </button>
          </div>
        </div>

        {/* Right Step Card */}
        <div className="lg:col-span-2 rounded-lg border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-5 flex flex-wrap gap-2 border-b border-slate-200 pb-3 dark:border-slate-800">
            {[
              { id: 1, label: "1. Organization" },
              { id: 2, label: "2. Mode" },
              { id: 3, label: "3. Provider" },
              { id: 4, label: "4. Program" },
              { id: 5, label: "5. Invite" },
              { id: 6, label: "6. Test Request" },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveStep(tab.id)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                  activeStep === tab.id
                    ? "bg-emerald-600 text-white"
                    : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {activeStep === 1 && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runAction(
                  () =>
                    apiFetch("/api/admin/onboarding/profile", {
                      method: "POST",
                      body: JSON.stringify({
                        organization_name: orgName,
                        intended_use: intendedUse,
                        expected_participants: Number(expectedParticipants),
                        timezone,
                      }),
                    }),
                  "Organization profile saved.",
                  2
                );
              }}
              className="space-y-4"
            >
              <div className="flex items-center gap-2">
                <Rocket className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Welcome to QuotaForge</h3>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-medium">Organization name</label>
                  <input
                    type="text"
                    required
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium">Intended use</label>
                  <select
                    value={intendedUse}
                    onChange={(e) => setIntendedUse(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  >
                    <option value="hackathon">Hackathon</option>
                    <option value="education">University / Bootcamp</option>
                    <option value="internal_team">Internal AI Team</option>
                    <option value="evaluation">Product Evaluation</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium">Expected participants</label>
                  <input
                    type="number"
                    min={1}
                    max={100000}
                    value={expectedParticipants}
                    onChange={(e) => setExpectedParticipants(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium">Timezone</label>
                  <input
                    type="text"
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              </div>
              <button
                type="submit"
                className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Save & Continue
              </button>
            </form>
          )}

          {activeStep === 2 && (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <Cpu className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Choose Operating Mode</h3>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => setOperatingMode("simulated")}
                  className={`rounded-lg border p-4 text-left ${
                    operatingMode === "simulated"
                      ? "border-emerald-600 bg-emerald-50/50 dark:bg-emerald-950/30"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="text-sm font-semibold">Simulated Provider (Recommended)</div>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                    Uses deterministic simulated responses with real gateway auth, rate limits,
                    budget reservations, and micro-dollar ledger accounting. Zero external API cost.
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() => setOperatingMode("live")}
                  className={`rounded-lg border p-4 text-left ${
                    operatingMode === "live"
                      ? "border-emerald-600 bg-emerald-50/50 dark:bg-emerald-950/30"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="text-sm font-semibold">Connect Real AI Provider (Gemini)</div>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                    Routes participant requests to Google Gemini using your own encrypted API key.
                    QuotaForge never supplies free live provider credits.
                  </p>
                </button>
              </div>
              <button
                type="button"
                onClick={() =>
                  runAction(
                    () =>
                      apiFetch("/api/admin/onboarding/mode", {
                        method: "POST",
                        body: JSON.stringify({ operating_mode: operatingMode }),
                      }),
                    `Operating mode set to ${operatingMode}.`,
                    3
                  )
                }
                className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
              >
                Confirm Mode & Continue
              </button>
            </div>
          )}

          {activeStep === 3 && (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Provider Configuration</h3>
              </div>
              {operatingMode === "simulated" ? (
                <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
                  <p className="font-semibold text-slate-900 dark:text-white">
                    Simulated mode is active
                  </p>
                  <p className="mt-1">
                    No external provider credentials are needed. Supported simulated models:{" "}
                    {simModelIds.length > 0 ? simModelIds.join(", ") : "demo-chat, demo-fast, demo-reasoner"}.
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveStep(2)}
                      className="rounded-md border border-slate-300 px-3 py-2 font-medium hover:bg-slate-100 dark:border-slate-700"
                    >
                      Back
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveStep(4)}
                      className="rounded-md bg-emerald-600 px-4 py-2 font-semibold text-white hover:bg-emerald-700"
                    >
                      Continue to Create Program
                    </button>
                  </div>
                </div>
              ) : (
                <div className="space-y-4">
                  {providerCred?.configured && (
                    <div className="flex items-center justify-between rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                      <span>
                        Configured Gemini key: <code>{providerCred.masked_key}</code> (Verified:{" "}
                        {String(providerCred.is_verified)})
                      </span>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            runAction(
                              () =>
                                apiFetch("/api/admin/onboarding/provider/verify", {
                                  method: "POST",
                                }),
                              "Provider credential verified."
                            )
                          }
                          className="rounded bg-emerald-700 px-2.5 py-1 text-white"
                        >
                          Verify
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            runAction(
                              () =>
                                apiFetch("/api/admin/onboarding/provider", { method: "DELETE" }),
                              "Provider credential removed."
                            )
                          }
                          className="inline-flex items-center gap-1 rounded bg-rose-600 px-2.5 py-1 text-white"
                        >
                          <Trash2 className="h-3 w-3" />
                          Remove
                        </button>
                      </div>
                    </div>
                  )}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      runAction(
                        () =>
                          apiFetch("/api/admin/onboarding/provider", {
                            method: "POST",
                            body: JSON.stringify({
                              provider: "gemini",
                              api_key: geminiKey,
                              default_model: defaultModel,
                            }),
                          }),
                        "Encrypted Gemini credential saved.",
                        4
                      );
                      setGeminiKey("");
                    }}
                    className="space-y-3"
                  >
                    <div>
                      <label className="block text-xs font-medium">Gemini API Key</label>
                      <input
                        type="password"
                        required
                        minLength={10}
                        value={geminiKey}
                        onChange={(e) => setGeminiKey(e.target.value)}
                        placeholder="AIza..."
                        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium">Default Model</label>
                      <input
                        type="text"
                        value={defaultModel}
                        onChange={(e) => setDefaultModel(e.target.value)}
                        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                      />
                    </div>
                    <button
                      type="submit"
                      className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                    >
                      Save Encrypted Credential
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}

          {activeStep === 4 && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const now = new Date();
                const ends = new Date(now.getTime() + 14 * 86400 * 1000);
                runAction(
                  () =>
                    apiFetch("/api/admin/programs", {
                      method: "POST",
                      body: JSON.stringify({
                        name: progName,
                        description: progDesc,
                        starts_at: now.toISOString(),
                        ends_at: ends.toISOString(),
                        total_budget_usd: Number(totalBudget),
                        default_participant_budget_usd: Number(defaultParticipantBudget),
                        max_daily_cost_usd: Number(dailyBudget),
                        allowed_models:
                          operatingMode === "simulated"
                            ? simModelIds.length > 0
                              ? simModelIds
                              : ["demo-chat", "demo-fast", "demo-reasoner"]
                            : [defaultModel],
                        auto_fund_simulated: operatingMode === "simulated",
                        rpm_limit: 30,
                        tpm_limit: 60000,
                        max_output_tokens: 1024,
                      }),
                    }),
                  "Program created successfully.",
                  5
                );
              }}
              className="space-y-4"
            >
              <div className="flex items-center gap-2">
                <FolderKanban className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Create First Program</h3>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium">Program name</label>
                  <input
                    type="text"
                    required
                    value={progName}
                    onChange={(e) => setProgName(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium">Description</label>
                  <input
                    type="text"
                    value={progDesc}
                    onChange={(e) => setProgDesc(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium">Total budget (USD)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={1}
                    value={totalBudget}
                    onChange={(e) => setTotalBudget(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium">Daily cap (USD)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0.5}
                    value={dailyBudget}
                    onChange={(e) => setDailyBudget(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium">Default participant credits (USD)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0.1}
                    value={defaultParticipantBudget}
                    onChange={(e) => setDefaultParticipantBudget(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setActiveStep(3)}
                  className="rounded-md border border-slate-300 px-3 py-2 text-xs font-medium hover:bg-slate-50 dark:border-slate-700"
                >
                  Back
                </button>
                <button
                  type="submit"
                  className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                >
                  Create Program & Continue
                </button>
              </div>
            </form>
          )}

          {activeStep === 5 && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                runAction(
                  async () => {
                    const res = await apiFetch("/api/admin/invitations", {
                      method: "POST",
                      body: JSON.stringify({
                        email: inviteEmail,
                        program_id: Number(inviteProgramId),
                        budget_usd: Number(inviteBudget),
                        expires_in_days: 7,
                      }),
                    });
                    setLastInviteUrl(res.accept_url || "");
                    setInviteEmail("");
                  },
                  "Participant invitation created!",
                  6
                );
              }}
              className="space-y-4"
            >
              <div className="flex items-center gap-2">
                <MailPlus className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Invite First Participant</h3>
              </div>
              {programs.length === 0 ? (
                <p className="text-xs text-amber-600">
                  Please create a program in Step 4 before sending invitations.
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-medium">Participant email</label>
                    <input
                      type="email"
                      required
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="participant@university.edu"
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium">Program</label>
                    <select
                      value={inviteProgramId}
                      onChange={(e) => setInviteProgramId(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                    >
                      {programs.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium">Allocated credits (USD)</label>
                    <input
                      type="number"
                      step="0.01"
                      min={0.1}
                      value={inviteBudget}
                      onChange={(e) => setInviteBudget(e.target.value)}
                      className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>
              )}
              <div className="flex flex-wrap gap-3">
                <button
                  type="submit"
                  disabled={programs.length === 0}
                  className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                >
                  Send Invitation
                </button>
                <Link
                  to="/admin/participants"
                  className="rounded-md border border-slate-300 px-4 py-2 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  Or Bulk Import CSV
                </Link>
              </div>
            </form>
          )}

          {activeStep === 6 && (
            <div className="space-y-4">
              <div className="flex items-center gap-2">
                <KeyRound className="h-5 w-5 text-emerald-600" />
                <h3 className="text-base font-semibold">Run First API Request</h3>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Participants join via their invitation link, generate their own scoped{" "}
                <code>{operatingMode === "simulated" ? "qf_demo_..." : "qf_live_..."}</code> key, and test requests in the Playground or via{" "}
                <code>POST /v1/chat/completions</code>.
              </p>
              {lastInviteUrl && (
                <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
                  <div className="font-semibold">Latest invitation link:</div>
                  <code className="mt-1 block break-all">{lastInviteUrl}</code>
                </div>
              )}
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setActiveStep(5)}
                  className="rounded-md border border-slate-300 px-3 py-2 text-xs font-medium hover:bg-slate-50 dark:border-slate-700"
                >
                  Back
                </button>
                <Link
                  to="/admin/invitations"
                  className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  Manage Invitations
                </Link>
                <Link
                  to="/admin/requests"
                  className="rounded-md border border-slate-300 px-4 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                >
                  View Request Logs
                </Link>
                <button
                  type="button"
                  onClick={() =>
                    runAction(
                      () => apiFetch("/api/admin/onboarding/complete", { method: "POST" }),
                      "Onboarding completed!"
                    )
                  }
                  className="rounded-md bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                >
                  Complete Onboarding
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
