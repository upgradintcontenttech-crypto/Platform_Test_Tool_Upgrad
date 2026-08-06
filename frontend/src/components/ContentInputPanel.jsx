import React, { useRef, useState } from 'react'
import { api, ApiError } from '../api.js'
import { Banner, Field, SectionCard, Spinner } from './ui.jsx'

const HOOK_TYPES = [
  ['', 'Let the model choose'],
  ['question', 'Question'],
  ['fact', 'Surprising fact'],
  ['quote', 'Verified quote'],
  ['statistic', 'Statistic'],
  ['scenario', 'Scenario'],
  ['analogy', 'Analogy'],
  ['misconception', 'Misconception'],
  ['challenge', 'Challenge'],
  ['example', 'Real-world example'],
  ['image', 'Image-based'],
]

const PLACEMENTS = [
  ['after_hook', 'After the hook'],
  ['after_connector', 'After the connector'],
  ['before_video', 'Before the video'],
  ['after_video_summary', 'After the video summary'],
]

const MAX_IMAGE_MB = 8

export default function ContentInputPanel({
  transcript,
  setTranscript,
  options,
  setOptions,
  onGenerate,
  busy,
  disabled,
  disabledReason,
}) {
  const fileRef = useRef(null)
  const imageRef = useRef(null)
  const [uploading, setUploading] = useState(false)
  const [fileNote, setFileNote] = useState(null)
  const [fileError, setFileError] = useState(null)

  const setOption = (key) => (event) => setOptions({ ...options, [key]: event.target.value })
  const setImage = (patch) => setOptions({ ...options, image: { ...options.image, ...patch } })

  const words = transcript.trim() ? transcript.trim().split(/\s+/).length : 0

  async function handleTranscriptFile(event) {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    setFileError(null)
    setFileNote(null)
    try {
      const data = await api.uploadTranscript(file)
      setTranscript(data.transcript)
      setFileNote(`Loaded ${data.filename} — ${data.words.toLocaleString()} words.`)
    } catch (err) {
      setFileError(err instanceof ApiError ? err.message : 'That file could not be read.')
    } finally {
      setUploading(false)
      if (fileRef.current) fileRef.current.value = ''
    }
  }

  function handleImageFile(event) {
    const file = event.target.files?.[0]
    if (!file) return
    if (!file.type.startsWith('image/')) {
      setFileError('That file is not an image.')
      return
    }
    if (file.size > MAX_IMAGE_MB * 1024 * 1024) {
      setFileError(`Images must be under ${MAX_IMAGE_MB} MB.`)
      return
    }
    const reader = new FileReader()
    reader.onload = () => setImage({ source_type: 'upload', source: String(reader.result), enabled: true })
    reader.onerror = () => setFileError('That image could not be read.')
    reader.readAsDataURL(file)
  }

  return (
    <SectionCard
      step={2}
      title="Transcript and details"
      description="The transcript drives everything. Optional fields sharpen the result but are not required."
    >
      <div className="space-y-5">
        <Field label="Video title" htmlFor="video-title" hint="Optional. Appears as the document title in the export.">
          <input
            id="video-title"
            className="input"
            value={options.video_title}
            onChange={setOption('video_title')}
            placeholder="e.g. How Compound Interest Works"
          />
        </Field>

        <Field
          label="Video transcript"
          htmlFor="transcript"
          required
          hint={`Paste the transcript, or upload .txt, .docx, .md, .vtt or .srt.${
            words ? ` Currently ${words.toLocaleString()} words.` : ''
          }`}
        >
          <textarea
            id="transcript"
            className="input min-h-[220px] font-mono text-xs leading-relaxed"
            value={transcript}
            onChange={(event) => setTranscript(event.target.value)}
            placeholder="Paste the full transcript of the existing video here…"
          />
        </Field>

        <div className="flex flex-wrap items-center gap-3">
          <input
            ref={fileRef}
            type="file"
            accept=".txt,.docx,.md,.vtt,.srt"
            className="hidden"
            onChange={handleTranscriptFile}
          />
          <button
            type="button"
            className="btn-secondary"
            onClick={() => fileRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? <Spinner /> : null}
            {uploading ? 'Reading…' : 'Upload transcript file'}
          </button>
          {transcript ? (
            <button type="button" className="btn-ghost" onClick={() => { setTranscript(''); setFileNote(null) }}>
              Clear transcript
            </button>
          ) : null}
        </div>

        {fileNote ? <Banner tone="success" onDismiss={() => setFileNote(null)}>{fileNote}</Banner> : null}
        {fileError ? <Banner tone="error" onDismiss={() => setFileError(null)}>{fileError}</Banner> : null}

        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Learner level" htmlFor="learner-level" hint="Defaults to General learner.">
            <input
              id="learner-level"
              className="input"
              value={options.learner_level}
              onChange={setOption('learner_level')}
              placeholder="General learner"
            />
          </Field>

          <Field label="Next topic" htmlFor="next-topic" hint="Left blank, the closing reads “[NEXT TOPIC]”.">
            <input
              id="next-topic"
              className="input"
              value={options.next_topic}
              onChange={setOption('next_topic')}
              placeholder="e.g. inflation and real returns"
            />
          </Field>

          <Field label="Preferred hook type" htmlFor="hook-type">
            <select
              id="hook-type"
              className="input"
              value={options.preferred_hook_type}
              onChange={setOption('preferred_hook_type')}
            >
              {HOOK_TYPES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <Field
          label="Additional instructions"
          htmlFor="instructions"
          hint="Optional. Tone, audience notes, things to avoid."
        >
          <textarea
            id="instructions"
            className="input min-h-[70px]"
            value={options.additional_instructions}
            onChange={setOption('additional_instructions')}
            placeholder="e.g. Keep the tone practical. Avoid finance jargon."
          />
        </Field>

        {/* --- optional image ------------------------------------------- */}
        <div className="rounded-lg border border-ink-200 bg-ink-50/60 p-4">
          <label className="flex items-center gap-2 text-sm font-medium text-ink-800">
            <input
              type="checkbox"
              className="h-4 w-4 rounded border-ink-300 text-indigo-600 focus:ring-indigo-500"
              checked={options.image.enabled}
              onChange={(event) => setImage({ enabled: event.target.checked })}
            />
            Include an image
          </label>

          {options.image.enabled ? (
            <div className="mt-4 space-y-4">
              <div className="flex flex-wrap gap-2">
                {[
                  ['url', 'Image URL'],
                  ['upload', 'Upload'],
                  ['research', 'From research'],
                ].map(([value, label]) => (
                  <button
                    key={value}
                    type="button"
                    className={`btn btn-xs ${
                      options.image.source_type === value
                        ? 'bg-indigo-600 text-white'
                        : 'border border-ink-300 bg-white text-ink-700 hover:bg-ink-50'
                    }`}
                    onClick={() => setImage({ source_type: value })}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {options.image.source_type === 'upload' ? (
                <div className="flex items-center gap-3">
                  <input ref={imageRef} type="file" accept="image/*" className="hidden" onChange={handleImageFile} />
                  <button type="button" className="btn-secondary btn-xs" onClick={() => imageRef.current?.click()}>
                    Choose image
                  </button>
                  {options.image.source.startsWith('data:') ? (
                    <span className="text-xs text-emerald-700">Image loaded.</span>
                  ) : null}
                </div>
              ) : (
                <Field
                  label="Image URL"
                  htmlFor="image-url"
                  hint={
                    options.image.source_type === 'research'
                      ? 'Paste a URL returned by TinyFish research, or select an image hook below.'
                      : 'Must be a direct link to an image file.'
                  }
                >
                  <input
                    id="image-url"
                    className="input"
                    value={options.image.source.startsWith('data:') ? '' : options.image.source}
                    onChange={(event) => setImage({ source: event.target.value })}
                    placeholder="https://…"
                  />
                </Field>
              )}

              {options.image.source.startsWith('data:') || /^https?:\/\//.test(options.image.source) ? (
                <img
                  src={options.image.source}
                  alt=""
                  className="max-h-40 rounded-lg border border-ink-200 object-contain"
                />
              ) : null}

              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Caption" htmlFor="image-caption">
                  <input
                    id="image-caption"
                    className="input"
                    value={options.image.caption}
                    onChange={(event) => setImage({ caption: event.target.value })}
                  />
                </Field>
                <Field label="Placement" htmlFor="image-placement">
                  <select
                    id="image-placement"
                    className="input"
                    value={options.image.placement}
                    onChange={(event) => setImage({ placement: event.target.value })}
                  >
                    {PLACEMENTS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
            </div>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-ink-200 pt-5">
          <button
            type="button"
            className="btn-primary"
            onClick={onGenerate}
            disabled={disabled || busy || !transcript.trim()}
            title={disabled ? disabledReason : undefined}
          >
            {busy ? <Spinner /> : null}
            {busy ? 'Generating…' : 'Generate Platform Text'}
          </button>
          {disabled ? <span className="text-sm text-ink-500">{disabledReason}</span> : null}
        </div>
      </div>
    </SectionCard>
  )
}
