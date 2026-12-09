import { useRef, useState } from 'react'
import type { ChangeEvent, DragEvent, FormEvent } from 'react'
import { FileArchive, Loader2, UploadCloud, X } from 'lucide-react'
import { twMerge } from 'tailwind-merge'

import { ApiError } from '../api/client'
import { useUploadProject } from '../hooks/useProjects'
import type { ProjectDetail } from '../types/project'
import { formatBytes } from '../utils/format'

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024

interface ProjectUploadFormProps {
  onUploaded: (project: ProjectDetail) => void
}

function validateArchive(file: File): string | undefined {
  if (!file.name.toLowerCase().endsWith('.zip')) return '仅支持 .zip 压缩包'
  if (file.size === 0) return '压缩包为空，无法导入'
  if (file.size > MAX_UPLOAD_BYTES) return '压缩包超过 50 MB 上传上限'
  return undefined
}

export function ProjectUploadForm({ onUploaded }: ProjectUploadFormProps) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [errors, setErrors] = useState<{ name?: string; file?: string }>({})
  const [serverError, setServerError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const mutation = useUploadProject()

  const applyFile = (candidate: File | undefined) => {
    if (!candidate) return
    const error = validateArchive(candidate)
    setErrors((previous) => ({ ...previous, file: error }))
    setFile(error ? null : candidate)
    setServerError(null)
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    applyFile(event.target.files?.[0])
    event.target.value = ''
  }

  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault()
    if (!mutation.isPending) applyFile(event.dataTransfer.files?.[0])
  }

  const clearFile = () => {
    setFile(null)
    setErrors((previous) => ({ ...previous, file: undefined }))
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = name.trim()
    const nextErrors: { name?: string; file?: string } = {}
    if (!trimmed) nextErrors.name = '请输入项目名称'
    else if (trimmed.length > 120) nextErrors.name = '项目名称不能超过 120 个字符'
    if (!file) nextErrors.file = '请选择要导入的 ZIP 压缩包'
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0 || !file) return

    setServerError(null)
    mutation.mutate(
      { name: trimmed, description: description.trim(), file },
      {
        onSuccess: onUploaded,
        onError: (error) => {
          setServerError(
            error instanceof ApiError ? error.message : '导入失败，请重试。',
          )
        },
      },
    )
  }

  return (
    <form onSubmit={handleSubmit} className="panel overflow-hidden">
      <div className="border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-center gap-2">
          <UploadCloud size={15} className="text-signal-300" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-mist-100">导入项目</h2>
          <span className="rounded border border-white/10 px-1.5 py-0.5 font-mono text-[9px] text-mist-500">
            ZIP
          </span>
        </div>
        <p className="mt-1.5 text-xs leading-relaxed text-mist-500">
          当前导入方式仅支持 ZIP 源码包；不会读取本地文件夹，也不会执行项目代码。
        </p>
      </div>

      <div className="space-y-4 p-5">
        <label className="block">
          <span className="field-label">项目名称</span>
          <input
            id="project-name"
            className="field-input mt-1.5"
            value={name}
            maxLength={120}
            onChange={(event) => setName(event.target.value)}
            placeholder="例如：支付服务 API"
            disabled={mutation.isPending}
          />
          {errors.name ? (
            <span className="mt-1 block text-[11px] text-rose-300">{errors.name}</span>
          ) : null}
        </label>

        <label className="block">
          <span className="field-label">项目描述（可选）</span>
          <textarea
            className="field-input mt-1.5 min-h-20 resize-y"
            value={description}
            maxLength={2000}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="项目用途、目标环境或本次审查重点"
            disabled={mutation.isPending}
          />
        </label>

        <div>
          <span className="field-label">源码包</span>
          <label
            htmlFor="project-archive"
            onDragOver={(event) => event.preventDefault()}
            onDrop={handleDrop}
            className={twMerge(
              'mt-1.5 flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed border-white/15 bg-ink-950/40 px-4 py-6 text-center transition hover:border-signal-400/40 hover:bg-white/[0.02]',
              mutation.isPending && 'cursor-not-allowed opacity-60',
            )}
          >
            <input
              ref={fileInputRef}
              id="project-archive"
              type="file"
              accept=".zip,application/zip"
              className="sr-only"
              onChange={handleFileChange}
              disabled={mutation.isPending}
            />
            {file ? (
              <>
                <FileArchive size={22} className="text-signal-300" aria-hidden="true" />
                <span className="flex max-w-full items-center gap-2 text-sm text-mist-100">
                  <span className="truncate">{file.name}</span>
                  <button
                    type="button"
                    onClick={(event) => {
                      event.preventDefault()
                      event.stopPropagation()
                      clearFile()
                    }}
                    className="text-mist-500 hover:text-rose-300"
                    aria-label="移除文件"
                  >
                    <X size={14} />
                  </button>
                </span>
                <span className="font-mono text-[10px] text-mist-500">
                  {formatBytes(file.size)} · 点击可重新选择
                </span>
              </>
            ) : (
              <>
                <UploadCloud size={22} className="text-mist-400" aria-hidden="true" />
                <span className="text-sm text-mist-200">拖放 ZIP，或点击选择</span>
                <span className="text-[11px] text-mist-500">
                  拒绝路径穿越、符号链接、加密条目和异常压缩包
                </span>
              </>
            )}
          </label>
          {errors.file ? (
            <p className="mt-1.5 text-[11px] text-rose-300" role="alert">
              {errors.file}
            </p>
          ) : null}
        </div>

        {serverError ? (
          <p className="rounded-md border border-rose-400/25 bg-rose-500/[0.06] px-3 py-2 text-[11px] leading-relaxed text-rose-200">
            {serverError}
          </p>
        ) : null}

        <div className="flex items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
          <span className="text-[10px] text-mist-500">上限 50 MB</span>
          <button type="submit" className="btn-primary" disabled={mutation.isPending}>
            {mutation.isPending ? (
              <Loader2 size={15} className="animate-spin" aria-hidden="true" />
            ) : (
              <UploadCloud size={15} aria-hidden="true" />
            )}
            {mutation.isPending ? '正在导入…' : '导入项目'}
          </button>
        </div>
      </div>
    </form>
  )
}
