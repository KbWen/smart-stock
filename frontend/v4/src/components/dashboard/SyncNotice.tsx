import React from 'react'
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react'
import type { SyncStatus } from '../../hooks/useSyncStatus'

const TONE = {
    ok: 'bg-sniper-green/10 text-sniper-green',
    partial: 'bg-yellow-500/10 text-yellow-400',
    failed: 'bg-red-900/20 text-red-300',
    unknown: 'bg-white/5 text-dark-muted',
} as const

function resultText({ lastResult, total, failedCount }: SyncStatus): string {
    const failed = failedCount > 0 ? `${total} 檔中有 ${failedCount} 檔失敗` : ''
    switch (lastResult) {
        case 'ok':
            return `上次同步完成，共 ${total} 檔${failed && `（${failed}）`}。`
        case 'partial':
            return `上次同步部分完成：${failed || '有股票失敗'}，那些股票仍是舊資料。`
        case 'failed':
            return failed
                ? `上次同步失敗：${failed}，資料可能沒有更新。`
                : '上次同步失敗，資料可能沒有更新。請查看伺服器紀錄後再試。'
        default:
            return `同步已結束，伺服器沒有回報結果${failed && `（${failed}）`}。`
    }
}

/** How the last sync ended, and why a start was refused. Stays until the next sync starts. */
const SyncNotice: React.FC<{ status: SyncStatus }> = ({ status }) => {
    const { isSyncing, lastResult, startError } = status
    if (isSyncing) return null
    const Icon = lastResult === 'ok' ? CheckCircle2 : lastResult === 'unknown' ? Info : AlertTriangle

    return (
        <>
            {startError && (
                <div role="alert" className={`flex items-center gap-2 px-4 py-2 text-xs ${TONE.failed}`}>
                    <AlertTriangle size={14} className="shrink-0" />
                    同步沒有開始：{startError}
                </div>
            )}
            {lastResult && (
                <div role="status" className={`flex items-center gap-2 px-4 py-2 text-xs ${TONE[lastResult]}`}>
                    <Icon size={14} className="shrink-0" />
                    {resultText(status)}
                </div>
            )}
        </>
    )
}

export default React.memo(SyncNotice)
