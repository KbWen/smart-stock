import React from 'react'

interface AIAnalystProps {
    summary: string | null
}

const AIAnalyst: React.FC<AIAnalystProps> = ({ summary }) => {
    return (
        <div className="border-t border-dark-border pt-4">
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold text-white">
                技術面摘要
            </h3>
            <div className="rounded-lg border-l-2 border-sniper-gold bg-dark-bg/30 p-3 text-sm leading-relaxed text-dark-muted whitespace-pre-line shadow-inner">
                {summary || '指標資料不足，沒有可寫的摘要。'}
            </div>
        </div>
    )
}

export default React.memo(AIAnalyst)
