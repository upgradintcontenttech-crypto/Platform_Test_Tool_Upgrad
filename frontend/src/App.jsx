import React, { useCallback, useMemo, useRef, useState } from 'react'
import { api, ApiError, downloadBlob } from './api.js'
import { Banner } from './components/ui.jsx'
import CredentialsPanel from './components/CredentialsPanel.jsx'
import ContentInputPanel from './components/ContentInputPanel.jsx'
import HookSelection from './components/HookSelection.jsx'
import ContentEditor from './components/ContentEditor.jsx'
import ContentPreview from './components/ContentPreview.jsx'

const EMPTY_CREDENTIALS = {
  openrouter_api_key: '',
  tinyfish_api_key: '',
  tinyfish_project_id: '',
}

const EMPTY_OPTIONS = {
  video_title: '',
  learner_level: 'General learner',
  next_topic: '',
  preferred_hook_type: '',
  additional_instructions: '',
  image: { enabled: false, source_type: 'url', source: '', caption: '', placement: 'after_hook' },
}

const UNDO_DEPTH = 25

export default function App() {
  const [credentials, setCredentials] = useState({ ...EMPTY_CREDENTIALS })
  const [credentialStatus, setCredentialStatus] = useState('idle')

  const [transcript, setTranscript] = useState('')
  const [options, setOptions] = useState({ ...EMPTY_OPTIONS })

  const [analysis, setAnalysis] = useState(null)
  const [hooks, setHooks] = useState([])
  const [selectedHookId, setSelectedHookId] = useState('')
  const [researchUsed, setResearchUsed] = useState(false)
  const [hookWarnings, setHookWarnings] = useState([])

  const [content, setContent] = useState(null)
  const [validation, setValidation] = useState(null)
  const [contentWarnings, setContentWarnings] = useState([])

  const [busyLabel, setBusyLabel] = useState(null) // 'hooks' | 'content' | 'research'
  const [sectionBusy, setSectionBusy] = useState(null)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState(null)
  const [exportError, setExportError] = useState(null)
  const [includeSourceLine, setIncludeSourceLine] = useState(true)

  const history = useRef([])
  const [canUndo, setCanUndo] = useState(false)

  const credentialsValid = credentialStatus === 'valid'
  const busy = busyLabel !== null

  const pushHistory = useCallback((snapshot) => {
    history.current = [...history.current, JSON.parse(JSON.stringify(snapshot))].slice(-UNDO_DEPTH)
    setCanUndo(true)
  }, [])

  const undo = useCallback(() => {
    const previous = history.current.pop()
    if (!previous) return
    setContent(previous.content)
    setValidation(previous.validation)
    setCanUndo(history.current.length > 0)
  }, [])

  const credentialPayload = useMemo(
    () => ({
      openrouter_api_key: credentials.openrouter_api_key,
      tinyfish_api_key: credentials.tinyfish_api_key,
      tinyfish_project_id: credentials.tinyfish_project_id || null,
    }),
    [credentials],
  )

  function handleError(err) {
    if (err?.name === 'AbortError') return
    if (err instanceof ApiError) {
      setError({ message: err.message, code: err.code, detail: err.detail })
      // An invalid key mid-flow should re-lock the Generate button.
      if (err.code === 'invalid_credentials' || err.code === 'missing_credentials') {
        setCredentialStatus('invalid')
      }
    } else {
      setError({ message: 'Something went wrong. Your inputs have been kept — try again.' })
    }
  }

  // --- step: analyse + generate hooks ---------------------------------

  async function generateHooks({ regenerateAll = false, requireResearch = false } = {}) {
    setError(null)
    setBusyLabel(requireResearch ? 'research' : 'hooks')
    try {
      let currentAnalysis = analysis
      if (!currentAnalysis || regenerateAll === false) {
        const analysed = await api.analyse({
          credentials: credentialPayload,
          transcript,
          options,
        })
        currentAnalysis = analysed.transcript_analysis
        setAnalysis(currentAnalysis)
      }

      const data = await api.generateHooks({
        credentials: credentialPayload,
        transcript,
        options,
        transcript_analysis: currentAnalysis,
        count: 3,
        avoid: requireResearch ? hooks.map((h) => h.content) : [],
        require_research: requireResearch,
      })

      setHooks(data.hook_candidates || [])
      setSelectedHookId(data.recommended_hook_id || data.hook_candidates?.[0]?.id || '')
      setResearchUsed(Boolean(data.research_used))
      setHookWarnings(data.warnings || [])
      if (data.transcript_analysis) setAnalysis(data.transcript_analysis)
    } catch (err) {
      handleError(err)
    } finally {
      setBusyLabel(null)
    }
  }

  async function regenerateOneHook(hookId) {
    setError(null)
    setBusyLabel('hooks')
    try {
      const data = await api.generateHooks({
        credentials: credentialPayload,
        transcript,
        options,
        transcript_analysis: analysis,
        count: 1,
        avoid: hooks.map((h) => h.content),
      })
      const replacement = data.hook_candidates?.[0]
      if (!replacement) {
        setHookWarnings(['The model did not return a replacement hook. Try again.'])
        return
      }
      setHooks((current) =>
        current.map((hook) =>
          hook.id === hookId ? { ...replacement, id: hookId, recommended: hook.recommended } : hook,
        ),
      )
      setHookWarnings(data.warnings || [])
      if (data.research_used) setResearchUsed(true)
    } catch (err) {
      handleError(err)
    } finally {
      setBusyLabel(null)
    }
  }

  function editHook(hookId, text) {
    setHooks((current) =>
      current.map((hook) => (hook.id === hookId ? { ...hook, content: text } : hook)),
    )
  }

  // --- step: generate the rest of the content --------------------------

  async function generateContent() {
    const selected = hooks.find((h) => h.id === selectedHookId)
    if (!selected) return
    setError(null)
    setBusyLabel('content')
    try {
      const data = await api.generateContent({
        credentials: credentialPayload,
        transcript,
        options,
        transcript_analysis: analysis,
        hook_candidates: hooks,
        selected_hook_id: selectedHookId,
        hook_text: selected.content,
      })
      history.current = []
      setCanUndo(false)
      setContent(data.content)
      setValidation(data.validation)
      setContentWarnings(data.warnings || [])
    } catch (err) {
      handleError(err)
    } finally {
      setBusyLabel(null)
    }
  }

  /** One click from the input panel: analyse -> hooks. */
  async function handleGenerate() {
    setContent(null)
    setValidation(null)
    setHooks([])
    setAnalysis(null)
    await generateHooks()
    document.getElementById('hooks-anchor')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  // --- editing ---------------------------------------------------------

  function updateField(key, value) {
    setContent((current) => {
      if (!current) return current
      const next = { ...current }
      if (key === 'video_summary') {
        // The editor sends the whole {opening, key_takeaways, closing} object.
        next.video_summary = { ...next.video_summary, ...value }
      } else if (key === 'key_takeaways') {
        next.video_summary = { ...next.video_summary, key_takeaways: value }
      } else if (key === 'video_summary_opening') {
        next.video_summary = { ...next.video_summary, opening: value }
      } else if (key === 'video_summary_closing') {
        next.video_summary = { ...next.video_summary, closing: value }
      } else {
        next[key] = value
      }
      return next
    })
  }

  async function sectionAction(section, action, instructions) {
    if (!content) return
    setError(null)
    setSectionBusy(section)
    pushHistory({ content, validation })
    try {
      const data = await api.regenerateSection({
        credentials: credentialPayload,
        transcript,
        options,
        content,
        section,
        action,
        instructions: instructions || '',
      })
      if (data.summary) updateField('video_summary', data.summary)
      else if (data.items) updateField('key_takeaways', data.items)
      else if (data.text != null) updateField(section, data.text)
      setValidation((current) => mergeValidation(current, data.validation, section))
    } catch (err) {
      handleError(err)
      undo()
    } finally {
      setSectionBusy(null)
    }
  }

  // --- export ----------------------------------------------------------

  async function exportDocx() {
    if (!content) return
    setExporting(true)
    setExportError(null)
    try {
      const { blob, filename } = await api.exportDocx({
        content,
        options,
        include_source_line: includeSourceLine,
      })
      downloadBlob(blob, filename)
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : 'The Word document could not be generated.')
    } finally {
      setExporting(false)
    }
  }

  const disabledReason = !credentialsValid
    ? 'Validate both credentials to enable generation.'
    : !transcript.trim()
      ? 'Add a transcript to continue.'
      : ''

  return (
    <div className="min-h-screen">
      <header className="border-b border-ink-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-5 sm:px-6">
          <div>
            <h1 className="text-lg font-semibold text-ink-900">AI Platform Text Generator</h1>
            <p className="mt-0.5 text-sm text-ink-500">
              Turn a video transcript into a hook, connector, introduction, summary and closing.
            </p>
          </div>
          <span className="badge bg-ink-100 text-ink-600">Bring your own credentials</span>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6">
        {error ? (
          <Banner
            tone="error"
            title={error.recoverable === false ? 'Generation stopped' : 'Something went wrong'}
            onDismiss={() => setError(null)}
          >
            <p>{error.message}</p>
            <p className="mt-1 text-xs opacity-80">
              Your transcript and settings have been kept.
              {error.detail ? ` (${error.detail})` : ''}
            </p>
          </Banner>
        ) : null}

        <CredentialsPanel
          credentials={credentials}
          setCredentials={setCredentials}
          status={credentialStatus}
          setStatus={setCredentialStatus}
        />

        <ContentInputPanel
          transcript={transcript}
          setTranscript={setTranscript}
          options={options}
          setOptions={setOptions}
          onGenerate={handleGenerate}
          busy={busyLabel === 'hooks' || busyLabel === 'research'}
          disabled={!credentialsValid}
          disabledReason={disabledReason}
        />

        <div id="hooks-anchor" />

        <HookSelection
          hooks={hooks}
          selectedId={selectedHookId}
          onSelect={setSelectedHookId}
          onEdit={editHook}
          onRegenerateOne={regenerateOneHook}
          onRegenerateAll={() => generateHooks({ regenerateAll: true })}
          onResearchMore={() => generateHooks({ requireResearch: true })}
          onContinue={generateContent}
          busy={busy}
          busyLabel={busyLabel}
          warnings={hookWarnings}
          researchUsed={researchUsed}
          hasContent={Boolean(content)}
        />

        <ContentEditor
          content={content}
          options={options}
          validation={validation}
          warnings={contentWarnings}
          onFieldChange={updateField}
          onSectionAction={sectionAction}
          onUndo={undo}
          canUndo={canUndo}
          onExport={exportDocx}
          busyKey={sectionBusy}
          exporting={exporting}
          exportError={exportError}
          onDismissExportError={() => setExportError(null)}
        />

        <ContentPreview
          content={content}
          options={options}
          validation={validation}
          onExport={exportDocx}
          exporting={exporting}
          exportError={exportError}
          onDismissExportError={() => setExportError(null)}
          includeSourceLine={includeSourceLine}
          setIncludeSourceLine={setIncludeSourceLine}
        />

        <footer className="pb-8 pt-2 text-center text-xs text-ink-400">
          Credentials are held in this tab only and are cleared when you close or refresh it.
        </footer>
      </main>
    </div>
  )
}

const SUMMARY_SECTIONS = [
  'video_summary',
  'video_summary_opening',
  'video_summary_closing',
  'key_takeaways',
]

/** Replace only the issues belonging to the section that just changed. */
function mergeValidation(current, incoming, section) {
  if (!current) return incoming
  // The summary parts are validated together, so regenerating it clears them all.
  const related = new Set(
    SUMMARY_SECTIONS.includes(section) ? SUMMARY_SECTIONS : [section],
  )
  const kept = current.issues.filter((issue) => !related.has(issue.section))
  const issues = [...kept, ...(incoming?.issues || [])]
  return {
    passed: !issues.some((issue) => issue.severity === 'error'),
    repaired: current.repaired,
    issues,
  }
}
