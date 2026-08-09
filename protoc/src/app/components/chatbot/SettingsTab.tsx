import React, { useState, useEffect } from 'react';
import { Activity, Server, Cpu, Check, Compass, Settings } from 'lucide-react';

interface SettingsTabProps {
  currentUser: any;
  bgTasksStatus: any;
  focusLessonId: number | null;
  focusLesson: any;
  lessonPlans: any[];
  aiMode: 'local' | 'api';
  setAiMode: (mode: 'local' | 'api') => void;
  localModel: '3b' | '7b';
  setLocalModel: (model: '3b' | '7b') => void;
  apiKey: string;
  setApiKey: (key: string) => void;
  apiModel: string;
  setApiModel: (model: string) => void;
  ragDepth: number;
  setRagDepth: (depth: number) => void;
  apiBaseUrl: string;
  setApiBaseUrl: (url: string) => void;
  chunkingConfig: any;
  setChunkingConfig: React.Dispatch<React.SetStateAction<any>>;
  savingConfig: boolean;
  handleSaveChunkingConfig: (config: any) => void;
  handleReprocess: (all: boolean) => void;
  handleResume: () => void;
  handleStopTask: (lessonId: number) => void;
}

interface ReprocessComboboxProps {
  options: any[];
  onRun: (lessonId: number) => void;
}

const ReprocessCombobox: React.FC<ReprocessComboboxProps> = ({ options, onRun }) => {
  const [query, setQuery] = React.useState('');
  const [selectedId, setSelectedId] = React.useState<number | null>(null);
  const [isOpen, setIsOpen] = React.useState(false);

  const filtered = React.useMemo(() => {
    if (!query.trim()) return options;
    const q = query.toLowerCase().trim();
    return options.filter((item: any) => item.title && item.title.toLowerCase().includes(q));
  }, [options, query]);

  const selectedItem = React.useMemo(() => {
    return options.find((item: any) => item.id === selectedId) || null;
  }, [options, selectedId]);

  return (
    <div style={{ marginTop: '6px', position: 'relative', display: 'flex', gap: '4px' }}>
      <div style={{ position: 'relative', flexGrow: 1 }}>
        <input
          type="text"
          value={isOpen ? query : (selectedItem ? `${selectedItem.title}` : query)}
          placeholder="🔍 Gõ tên bài giảng để chọn & tìm..."
          onFocus={() => { setIsOpen(true); setQuery(''); }}
          onChange={(e) => { setQuery(e.target.value); setIsOpen(true); }}
          onBlur={() => setTimeout(() => setIsOpen(false), 200)}
          style={{
            width: '100%',
            background: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: '6px',
            padding: '5px 8px',
            fontSize: '9px',
            color: '#1e293b',
            fontWeight: 600,
            outline: 'none',
            boxSizing: 'border-box'
          }}
        />

        {isOpen && (
          <div style={{
            position: 'absolute',
            left: 0,
            right: 0,
            top: '100%',
            marginTop: '2px',
            maxHeight: '160px',
            overflowY: 'auto',
            background: '#ffffff',
            border: '1px solid #cbd5e1',
            borderRadius: '6px',
            boxShadow: '0 4px 12px rgba(0,0,0,0.15)',
            zIndex: 99,
            display: 'flex',
            flexDirection: 'column'
          }}>
            {filtered.length === 0 ? (
              <div style={{ padding: '6px 8px', fontSize: '8.5px', color: '#94a3b8', fontStyle: 'italic' }}>
                Không tìm thấy bài giảng phù hợp
              </div>
            ) : (
              filtered.map((item: any) => (
                <div
                  key={item.id}
                  onMouseDown={() => {
                    setSelectedId(item.id);
                    setQuery(item.title);
                    setIsOpen(false);
                  }}
                  style={{
                    padding: '5px 8px',
                    fontSize: '8.5px',
                    color: '#334155',
                    fontWeight: selectedId === item.id ? 700 : 500,
                    background: selectedId === item.id ? '#eff6ff' : '#fff',
                    cursor: 'pointer',
                    borderBottom: '1px solid #f1f5f9',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center'
                  }}
                >
                  <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '80%' }}>
                    📄 {item.title}
                  </span>
                  <span style={{ fontSize: '7.5px', color: item.ai_processing_status === 'COMPLETED' ? '#16a34a' : '#d97706', fontWeight: 700 }}>
                    {item.ai_processing_status || 'READY'}
                  </span>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      <button
        type="button"
        onClick={() => {
          if (!selectedId) {
            alert('Vui lòng gõ và chọn 1 bài giảng trong danh sách!');
            return;
          }
          onRun(selectedId);
        }}
        style={{
          padding: '4px 10px',
          background: selectedId ? '#3b82f6' : '#cbd5e1',
          color: '#fff',
          border: 'none',
          borderRadius: '6px',
          fontSize: '8.5px',
          fontWeight: 800,
          cursor: selectedId ? 'pointer' : 'not-allowed',
          flexShrink: 0
        }}
      >
        🧹 Clear & Run
      </button>
    </div>
  );
};

const PRESET_MODELS = [
  // Gemini Models
  { provider: 'Gemini', name: 'gemini-1.5-flash', tag: 'Fast / Standard' },
  { provider: 'Gemini', name: 'gemini-1.5-pro', tag: 'High Precision' },
  { provider: 'Gemini', name: 'gemini-2.0-flash-exp', tag: 'Experimental' },
  { provider: 'Gemini', name: 'gemini-2.5-flash', tag: 'Custom Flash' },
  { provider: 'Gemini', name: 'gemini-2.5-pro', tag: 'Custom Pro' },
  
  // OpenAI ChatGPT Models
  { provider: 'ChatGPT', name: 'gpt-4o-mini', tag: 'Fast / Cheap' },
  { provider: 'ChatGPT', name: 'gpt-4o', tag: 'Omni High Quality' },
  { provider: 'ChatGPT', name: 'gpt-4-turbo', tag: 'Turbo Pro' },
  { provider: 'ChatGPT', name: 'o1-mini', tag: 'Reasoning Fast' },
  { provider: 'ChatGPT', name: 'o3-mini', tag: 'Reasoning New' },
  
  // Anthropic Claude Models
  { provider: 'Claude', name: 'claude-3-5-sonnet-20241022', tag: 'Thinking / Coding' },
  { provider: 'Claude', name: 'claude-3-5-haiku-20241022', tag: 'Fast Light' },
  { provider: 'Claude', name: 'claude-3-opus-20240229', tag: 'Deep Analysis' },
  
  // OpenSource / DeepSeek / Meta Llama
  { provider: 'DeepSeek', name: 'deepseek-reasoner', tag: 'R1 Reasoning' },
  { provider: 'DeepSeek', name: 'deepseek-chat', tag: 'V3 Chat' },
  { provider: 'Meta Llama', name: 'meta-llama/llama-3.3-70b-instruct', tag: 'Open Source 70B' },
  { provider: 'GPT OSS', name: 'gpt-oss-120b', tag: 'Open Source 120B' }
];

const ApiModelCombobox = ({ value, onChange }: { value: string, onChange: (val: string) => void }) => {
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState(value || '');

  useEffect(() => {
    setQuery(value || '');
  }, [value]);

  const filtered = PRESET_MODELS.filter(item =>
    item.name.toLowerCase().includes(query.toLowerCase()) ||
    item.provider.toLowerCase().includes(query.toLowerCase()) ||
    item.tag.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <div style={{ display: 'flex', alignItems: 'center', position: 'relative' }}>
        <input
          type="text"
          value={query}
          onFocus={() => setIsOpen(true)}
          onBlur={() => setTimeout(() => setIsOpen(false), 200)}
          onChange={(e) => {
            setQuery(e.target.value);
            onChange(e.target.value);
            setIsOpen(true);
          }}
          placeholder="Click để chọn hoặc gõ tên mô hình (Ví dụ: gemini-1.5-flash, gpt-4o-mini...)"
          style={{
            width: '100%',
            padding: '6px 28px 6px 10px',
            background: '#f8fafc',
            border: '1px solid #cbd5e1',
            borderRadius: '6px',
            fontSize: '9.5px',
            fontWeight: 600,
            color: '#1e293b',
            outline: 'none',
            boxSizing: 'border-box',
            transition: 'border-color 0.15s, box-shadow 0.15s'
          }}
        />
        <div style={{
          position: 'absolute',
          right: '8px',
          pointerEvents: 'none',
          fontSize: '9px',
          color: '#64748b',
          display: 'flex',
          alignItems: 'center'
        }}>
          ▼
        </div>
      </div>

      {isOpen && (
        <div style={{
          position: 'absolute',
          left: 0,
          right: 0,
          top: '100%',
          marginTop: '3px',
          maxHeight: '210px',
          overflowY: 'auto',
          background: '#ffffff',
          border: '1px solid #cbd5e1',
          borderRadius: '8px',
          boxShadow: '0 8px 24px rgba(0,0,0,0.12)',
          zIndex: 9999,
          display: 'flex',
          flexDirection: 'column'
        }}>
          {filtered.length === 0 ? (
            <div style={{ padding: '8px 10px', fontSize: '9px', color: '#64748b', background: '#f8fafc' }}>
              💡 Tùy chỉnh: Giữ nguyên tên <strong>"{query}"</strong> để sử dụng mô hình này.
            </div>
          ) : (
            filtered.map((item, idx) => (
              <div
                key={idx}
                onMouseDown={() => {
                  setQuery(item.name);
                  onChange(item.name);
                  setIsOpen(false);
                }}
                style={{
                  padding: '6px 10px',
                  fontSize: '9px',
                  color: query === item.name ? '#2563eb' : '#334155',
                  fontWeight: query === item.name ? 800 : 500,
                  background: query === item.name ? '#eff6ff' : '#ffffff',
                  cursor: 'pointer',
                  borderBottom: '1px solid #f1f5f9',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  transition: 'background 0.1s'
                }}
                onMouseEnter={e => {
                  if (query !== item.name) (e.currentTarget as HTMLElement).style.background = '#f8fafc';
                }}
                onMouseLeave={e => {
                  if (query !== item.name) (e.currentTarget as HTMLElement).style.background = '#ffffff';
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', overflow: 'hidden' }}>
                  <span style={{
                    fontSize: '7.5px',
                    padding: '1px 5px',
                    borderRadius: '4px',
                    fontWeight: 700,
                    background: item.provider === 'Gemini' ? '#dbeafe' : item.provider === 'ChatGPT' ? '#dcfce7' : item.provider === 'Claude' ? '#f3e8ff' : '#ffe4e6',
                    color: item.provider === 'Gemini' ? '#1d4ed8' : item.provider === 'ChatGPT' ? '#15803d' : item.provider === 'Claude' ? '#7e22ce' : '#be123c'
                  }}>
                    {item.provider}
                  </span>
                  <code style={{ fontSize: '9px', fontFamily: 'monospace', fontWeight: 600 }}>{item.name}</code>
                </div>
                <span style={{ fontSize: '7.5px', color: '#94a3b8', fontStyle: 'italic' }}>
                  {item.tag}
                </span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};

export default function SettingsTab({
  currentUser,
  bgTasksStatus,
  focusLessonId,
  focusLesson,
  lessonPlans,
  aiMode,
  setAiMode,
  localModel,
  setLocalModel,
  apiKey,
  setApiKey,
  apiModel,
  setApiModel,
  ragDepth,
  setRagDepth,
  apiBaseUrl,
  setApiBaseUrl,
  chunkingConfig,
  setChunkingConfig,
  savingConfig,
  handleSaveChunkingConfig,
  handleReprocess,
  handleResume,
  handleStopTask,
}: SettingsTabProps) {

  const getStepStatus = (stepIndex: number, currentStepStr: string): 'pending' | 'active' | 'completed' => {
    if (!currentStepStr) return 'pending';
    const cleanStep = currentStepStr.toLowerCase();
    const phaseKeywords = [
      ['word', 'docx', 'convert', 'parse'],
      ['chunk', 'split', 'semantic'],
      ['embed', 'vector', 'metadata'],
      ['extract', 'entity', 'relation', 'concept'],
      ['obsidian', 'sync', 'vault', 'note']
    ];
    let activeIdx = -1;
    for (let i = 0; i < phaseKeywords.length; i++) {
      if (phaseKeywords[i].some(kw => cleanStep.includes(kw))) {
        activeIdx = i;
        break;
      }
    }
    if (activeIdx === -1) {
      if (cleanStep.includes('done') || cleanStep.includes('finish') || cleanStep.includes('success')) {
        return 'completed';
      }
      return 'pending';
    }
    if (stepIndex < activeIdx) return 'completed';
    if (stepIndex === activeIdx) return 'active';
    return 'pending';
  };

  return (
    <div style={{ flexGrow: 1, overflowY: 'auto', overscrollBehavior: 'contain', padding: '14px', fontSize: '12px', color: '#475569', display: 'flex', flexDirection: 'column', gap: '14px' }}>
      
      {/* SECTION 1: AI PROCESSING HUB (CHỈ DÀNH CHO ADMIN) */}
      {currentUser?.role === 'ADMIN' && (
        <div style={{
          background: 'linear-gradient(180deg, #ffffff 0%, #f8fafc 100%)',
          border: '1px solid #e2e8f0',
          borderRadius: '12px',
          padding: '12px',
          boxShadow: '0 4px 12px rgba(0,0,0,0.02)',
        }}>
          <h3 style={{ fontSize: '11px', fontWeight: 800, color: '#1e293b', textTransform: 'uppercase', letterSpacing: '0.5px', display: 'flex', alignItems: 'center', gap: '6px', margin: '0 0 10px 0', borderBottom: '1px solid #f1f5f9', paddingBottom: '6px' }}>
            <Activity className="w-4 h-4 text-blue-500 animate-pulse" />
            AI Processing Hub & Dashboard
          </h3>

        {bgTasksStatus ? (
          <div>
            {/* Metric Grid */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: '6px', marginBottom: '10px' }}>
              {[
                { label: 'Tổng số', val: bgTasksStatus.stats?.total_lessons || 0, color: '#475569', bg: '#f1f5f9' },
                { label: 'Đã xong', val: bgTasksStatus.stats?.completed || 0, color: '#16a34a', bg: '#dcfce7' },
                { label: 'Chờ/Lỗi', val: `${bgTasksStatus.stats?.pending || 0}/${bgTasksStatus.stats?.failed || 0}`, color: '#d97706', bg: '#fef3c7' },
                { label: 'Tỷ lệ', val: `${bgTasksStatus.stats?.success_rate_percent || 100}%`, color: '#2563eb', bg: '#dbeafe' },
              ].map((m, idx) => (
                <div key={idx} style={{ background: m.bg, borderRadius: '8px', padding: '6px 4px', textAlign: 'center', border: '1px solid rgba(0,0,0,0.02)' }}>
                  <span style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase' }}>{m.label}</span>
                  <span style={{ fontSize: '11px', fontWeight: 900, color: m.color }}>{m.val}</span>
                </div>
              ))}
            </div>

            {/* Progress bar */}
            <div style={{ marginBottom: '12px' }}>
              <div style={{ display: 'flex', justifyBetween: 'space-between', fontSize: '9px', fontWeight: 700, color: '#64748b', marginBottom: '3px' }}>
                <span>Tiến trình xử lý tri thức hệ thống</span>
                <span>{bgTasksStatus.stats?.success_rate_percent || 100}%</span>
              </div>
              <div style={{ width: '100%', height: '6px', background: '#e2e8f0', borderRadius: '3px', overflow: 'hidden' }}>
                <div style={{
                  width: `${bgTasksStatus.stats?.success_rate_percent || 100}%`,
                  height: '100%',
                  background: 'linear-gradient(90deg, #3b82f6, #6366f1)',
                  borderRadius: '3px',
                  boxShadow: '0 0 8px rgba(99, 102, 241, 0.4)',
                  transition: 'width 0.5s ease-out'
                }} />
              </div>
            </div>

            {/* Active Task Timeline Roadmap */}
            {bgTasksStatus.active_task ? (
              <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '10px' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '8px', gap: '8px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <div style={{
                      width: '12px',
                      height: '12px',
                      border: '2px solid #3b82f6',
                      borderTop: '2px solid transparent',
                      borderRadius: '50%',
                      animation: 'spin 1s linear infinite',
                      flexShrink: 0
                    }} />
                    <p style={{ margin: 0, fontSize: '10px', color: '#1e293b', lineHeight: 1.3, fontWeight: 700 }}>
                      🎯 Đang xử lý: <span style={{ color: '#2563eb' }}>{bgTasksStatus.active_task.title}</span>
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleStopTask(bgTasksStatus.active_task.id)}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '3px',
                      padding: '3px 8px',
                      background: '#fee2e2',
                      border: '1px solid #fecaca',
                      borderRadius: '6px',
                      color: '#dc2626',
                      fontSize: '8.5px',
                      fontWeight: 800,
                      cursor: 'pointer',
                      transition: 'all 0.15s',
                      flexShrink: 0
                    }}
                    onMouseEnter={e => { (e.currentTarget as HTMLElement).style.background = '#fca5a5'; }}
                    onMouseLeave={e => { (e.currentTarget as HTMLElement).style.background = '#fee2e2'; }}
                  >
                    🛑 Dừng
                  </button>
                </div>
                
                <div style={{
                  background: '#eff6ff',
                  border: '1px solid #bfdbfe',
                  borderRadius: '8px',
                  padding: '6px 8px',
                  fontSize: '9px',
                  color: '#1d4ed8',
                  marginBottom: '10px',
                  fontWeight: 600,
                  lineHeight: 1.4,
                  wordBreak: 'break-word',
                  display: 'flex',
                  gap: '4px',
                  alignItems: 'flex-start'
                }}>
                  <span>⚙️</span>
                  <span>{bgTasksStatus.active_task.step}</span>
                </div>

                {/* Roadmap steps */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', position: 'relative', paddingLeft: '16px' }}>
                  <div style={{ position: 'absolute', left: '6px', top: '4px', bottom: '12px', width: '1.5px', background: '#e2e8f0', zIndex: 0 }} />
                  
                  {[
                    { label: 'Phase 1: Parse & Convert', desc: 'Trích xuất văn bản Word sang Markdown' },
                    { label: 'Phase 2: Semantic Chunking', desc: 'Chia nhỏ tài liệu theo headings' },
                    { label: 'Phase 3: Embedding Generation', desc: 'Ghép Metadata và nhúng vector' },
                    { label: 'Phase 4: Concept Extraction', desc: 'LLM bóc tách thực thể & quan hệ' },
                    { label: 'Phase 5: Obsidian Sync', desc: 'Đồng bộ WikiNotes chéo vào Vault' }
                  ].map((step, sIdx) => {
                    const stepStatus = getStepStatus(sIdx, bgTasksStatus.active_task.step);
                    const isCompleted = stepStatus === 'completed';
                    const isActive = stepStatus === 'active';

                    return (
                      <div key={sIdx} style={{ display: 'flex', gap: '8px', position: 'relative', zIndex: 1 }}>
                        <div style={{
                          position: 'absolute',
                          left: '-14px',
                          top: '2px',
                          width: '9px',
                          height: '9px',
                          borderRadius: '50%',
                          background: isCompleted ? '#22c55e' : isActive ? '#3b82f6' : '#cbd5e1',
                          border: `2px solid ${isCompleted ? '#dcfce7' : isActive ? '#dbeafe' : '#f1f5f9'}`,
                          boxShadow: isActive ? '0 0 8px #3b82f6' : 'none',
                          animation: isActive ? 'pulseDot 1.2s infinite' : 'none',
                        }} />
                        <div style={{ minWidth: 0 }}>
                          <span style={{
                            display: 'block',
                            fontSize: '9px',
                            fontWeight: (isActive || isCompleted) ? 800 : 500,
                            color: isCompleted ? '#16a34a' : isActive ? '#2563eb' : '#94a3b8',
                          }}>
                            {step.label}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (bgTasksStatus.pending_queue && bgTasksStatus.pending_queue.length > 0) || (bgTasksStatus.stats?.pending > 0) ? (
              <div style={{
                background: '#fef3c7',
                border: '1px solid #fde68a',
                borderRadius: '10px',
                padding: '10px',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                color: '#b45309'
              }}>
                <div style={{
                  width: '12px',
                  height: '12px',
                  border: '2px solid #b45309',
                  borderTop: '2px solid transparent',
                  borderRadius: '50%',
                  animation: 'spin 1s linear infinite',
                  flexShrink: 0
                }} />
                <span style={{ fontSize: '10px', fontWeight: 650 }}>Đang chuẩn bị xử lý tác vụ tiếp theo trong hàng chờ...</span>
              </div>
            ) : (
              <div style={{
                background: '#f0fdf4',
                border: '1px solid #bbf7d0',
                borderRadius: '10px',
                padding: '10px',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                color: '#15803d'
              }}>
                <Check className="w-4 h-4 flex-shrink-0" />
                <span style={{ fontSize: '10px', fontWeight: 650 }}>Hệ thống nhàn rỗi. Tất cả tài liệu đã được xử lý xong!</span>
              </div>
            )}

            {/* Reprocess Controls Panel */}
            <div style={{
              marginTop: '12px',
              padding: '8px',
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: '8px',
              display: 'flex',
              flexDirection: 'column',
              gap: '6px'
            }}>
              <span style={{ fontSize: '8.5px', fontWeight: 800, color: '#64748b', textTransform: 'uppercase', display: 'block' }}>
                ⚡️ Công cụ chạy lại (Reprocess AI RAG)
              </span>
              
              <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '6px' }}>
                {focusLessonId && (
                  <button
                    type="button"
                    onClick={() => handleReprocess(false)}
                    style={{
                      padding: '6px 8px',
                      background: '#eff6ff',
                      border: '1px solid #bfdbfe',
                      borderRadius: '6px',
                      color: '#2563eb',
                      fontSize: '9px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '3px',
                      transition: 'all 0.15s'
                    }}
                    onMouseEnter={e => { (e.currentTarget as HTMLElement).style.background = '#dbeafe'; }}
                    onMouseLeave={e => { (e.currentTarget as HTMLElement).style.background = '#eff6ff'; }}
                  >
                    🔄 Chạy lại bài đang xem
                  </button>
                )}
                
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                  <button
                    type="button"
                    onClick={() => handleReprocess(true)}
                    style={{
                      padding: '6px 8px',
                      background: 'linear-gradient(135deg, #3b82f6, #6366f1)',
                      border: 'none',
                      borderRadius: '6px',
                      color: '#fff',
                      fontSize: '9px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '3px',
                      boxShadow: '0 2px 6px rgba(99, 102, 241, 0.2)',
                      transition: 'opacity 0.15s'
                    }}
                    onMouseEnter={e => { (e.currentTarget as HTMLElement).style.opacity = '0.9'; }}
                    onMouseLeave={e => { (e.currentTarget as HTMLElement).style.opacity = '1'; }}
                  >
                    🚀 Chạy lại toàn hệ thống
                  </button>

                  <button
                    type="button"
                    onClick={handleResume}
                    style={{
                      padding: '6px 8px',
                      background: '#f0fdf4',
                      border: '1px solid #bbf7d0',
                      borderRadius: '6px',
                      color: '#16a34a',
                      fontSize: '9px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      gap: '3px',
                      transition: 'all 0.15s'
                    }}
                    onMouseEnter={e => { (e.currentTarget as HTMLElement).style.background = '#dcfce7'; }}
                    onMouseLeave={e => { (e.currentTarget as HTMLElement).style.background = '#f0fdf4'; }}
                  >
                    ▶️ Tiếp tục chạy từ điểm dừng
                  </button>
                </div>

                {/* Combobox Tìm kiếm & Chọn bài giảng cụ thể để Clear RAG & Chạy lại */}
                {currentUser?.role === 'ADMIN' && (() => {
                  const allOptions = (bgTasksStatus?.all_lessons && bgTasksStatus.all_lessons.length > 0
                    ? bgTasksStatus.all_lessons
                    : (lessonPlans || []).map(lp => ({ id: lp.id, title: lp.title, ai_processing_status: lp.ai_processing_status || 'READY' }))
                  );

                  return <ReprocessCombobox
                    options={allOptions}
                    onRun={(lessonId) => {
                      const selected = allOptions.find((l: any) => l.id === lessonId);
                      if (window.confirm(`Clear RAG cũ và chạy lại xử lý cho bài giảng "${selected?.title || lessonId}"?`)) {
                        axios.post('/api/bg-tasks/reprocess/', {
                          lesson_id: lessonId,
                          ai_mode: aiMode,
                          local_model: localModel,
                          api_key: apiKey,
                          api_model: apiModel
                        }).then(() => alert('Đã đưa bài giảng vào hàng chờ chạy lại thành công!'))
                          .catch(() => alert('Lỗi kích hoạt chạy lại.'));
                      }
                    }}
                  />;
                })()}
              </div>
            </div>

            {/* Failed Tasks Section for Admin */}
            {bgTasksStatus.failed_lessons && bgTasksStatus.failed_lessons.length > 0 && (
              <div style={{
                marginTop: '10px',
                background: '#fef2f2',
                border: '1px solid #fecaca',
                borderRadius: '10px',
                padding: '10px'
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                  <span style={{ fontSize: '9px', fontWeight: 800, color: '#dc2626', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: '4px' }}>
                    🚨 Tài liệu bị lỗi ({bgTasksStatus.failed_lessons.length})
                  </span>
                  <button
                    type="button"
                    onClick={() => handleReprocess(true)}
                    style={{
                      padding: '2px 6px',
                      background: '#dc2626',
                      color: '#fff',
                      border: 'none',
                      borderRadius: '4px',
                      fontSize: '8px',
                      fontWeight: 800,
                      cursor: 'pointer'
                    }}
                  >
                    🔄 Thử lại tất cả
                  </button>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', maxHeight: '140px', overflowY: 'auto' }}>
                  {bgTasksStatus.failed_lessons.map((failedItem: any) => (
                    <div
                      key={failedItem.id}
                      style={{
                        background: '#ffffff',
                        border: '1px solid #fee2e2',
                        borderRadius: '8px',
                        padding: '6px 8px',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '4px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontWeight: 700, fontSize: '9.5px', color: '#991b1b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: '75%' }}>
                          📄 {failedItem.title}
                        </span>
                        <div style={{ display: 'flex', gap: '4px' }}>
                          <button
                            type="button"
                            title="Xóa dữ liệu RAG cũ và chạy lại bài học này"
                            onClick={() => {
                              if (window.confirm(`Xóa RAG cũ và chạy lại xử lý cho bài "${failedItem.title}"?`)) {
                                axios.post('/api/bg-tasks/reprocess/', {
                                  lesson_id: failedItem.id,
                                  ai_mode: aiMode,
                                  local_model: localModel,
                                  api_key: apiKey,
                                  api_model: apiModel
                                }).then(() => alert('Đã đưa bài học vào hàng chờ chạy lại!'))
                                  .catch(() => alert('Lỗi kích hoạt chạy lại.'));
                              }
                            }}
                            style={{
                              padding: '2px 5px',
                              background: '#eff6ff',
                              border: '1px solid #bfdbfe',
                              color: '#2563eb',
                              borderRadius: '4px',
                              fontSize: '8px',
                              fontWeight: 700,
                              cursor: 'pointer'
                            }}
                          >
                            🧹 Clear & Run
                          </button>
                        </div>
                      </div>
                      <p style={{ margin: 0, fontSize: '8.5px', color: '#b91c1c', background: '#fff5f5', padding: '3px 6px', borderRadius: '4px', border: '1px solid #fed7aa', wordBreak: 'break-word', fontFamily: 'monospace' }}>
                        ⚠️ {failedItem.error}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div style={{ textAlign: 'center', padding: '12px' }}>
            <div style={{ width: '12px', height: '12px', border: '2px solid #3b82f6', borderTop: '2px solid transparent', borderRadius: '50%', animation: 'spin 1s linear infinite', margin: '0 auto' }} />
          </div>
        )}
      </div>
      )}

      {/* SECTION 1.5: SYSTEM CONFIGURATION */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '12px',
        boxShadow: '0 4px 12px rgba(0,0,0,0.02)',
        marginBottom: '10px'
      }}>
        <h3 style={{ fontSize: '11px', fontWeight: 800, color: '#1e293b', textTransform: 'uppercase', letterSpacing: '0.5px', display: 'flex', alignItems: 'center', gap: '6px', margin: '0 0 10px 0', borderBottom: '1px solid #f1f5f9', paddingBottom: '6px' }}>
          <Server className="w-4 h-4 text-blue-500" />
          Cấu hình kết nối Backend
        </h3>
        <div>
          <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '2px' }}>URL Backend API (Render)</label>
          <input
            type="text"
            value={apiBaseUrl}
            onChange={(e) => setApiBaseUrl(e.target.value)}
            placeholder="Trống: Tự động dùng URL build của Vercel"
            style={{
              width: '100%', padding: '5px 8px',
              background: '#f8fafc', border: '1px solid #e2e8f0',
              borderRadius: '6px', fontSize: '10px', color: '#1e293b',
              outline: 'none', boxSizing: 'border-box',
            }}
          />
          <p style={{ fontSize: '8px', color: '#94a3b8', margin: '3px 0 0 0', lineHeight: '1.2' }}>
            Ví dụ: <code>https://he-thong-qltt-backend.onrender.com</code>. Thay đổi này sẽ được áp dụng ngay lập tức cho upload, chatbot và đồ thị.
          </p>
        </div>
      </div>

      {/* SECTION 2: AI ENGINE CONFIGURATION */}
      <div style={{
        background: '#ffffff',
        border: '1px solid #e2e8f0',
        borderRadius: '12px',
        padding: '12px',
        boxShadow: '0 4px 12px rgba(0,0,0,0.02)',
      }}>
        <h3 style={{ fontSize: '11px', fontWeight: 800, color: '#1e293b', textTransform: 'uppercase', letterSpacing: '0.5px', display: 'flex', alignItems: 'center', gap: '6px', margin: '0 0 10px 0', borderBottom: '1px solid #f1f5f9', paddingBottom: '6px' }}>
          <Cpu className="w-4 h-4 text-blue-500" />
          Cấu hình mô hình AI mặc định
        </h3>

        <div style={{ marginBottom: '10px', display: 'flex', flexDirection: 'column', gap: '6px' }}>
          <div>
            <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '2px' }}>Tên mô hình API</label>
            <ApiModelCombobox
              value={apiModel}
              onChange={(val) => setApiModel(val)}
            />
          </div>
          <div>
            <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '2px' }}>Mã API Key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="sk-proj-xxx hoặc AIzaSy..."
              style={{
                width: '100%', padding: '5px 8px',
                background: '#f8fafc', border: '1px solid #e2e8f0',
                borderRadius: '6px', fontSize: '10px', color: '#1e293b',
                outline: 'none', fontFamily: 'monospace', boxSizing: 'border-box',
              }}
            />
          </div>
        </div>

        <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: '8px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '10px', marginBottom: '3px' }}>
            <span style={{ color: '#64748b', display: 'flex', alignItems: 'center', gap: '3px' }}>
              <Compass className="w-3.5 h-3.5 text-blue-500" /> Độ sâu Graph RAG
            </span>
            <strong style={{ color: '#1e293b', fontWeight: 800 }}>{ragDepth} hops</strong>
          </div>
          <input
            type="range"
            min={1}
            max={3}
            step={1}
            value={ragDepth}
            onChange={(e) => setRagDepth(parseInt(e.target.value))}
            style={{ width: '100%', accentColor: '#3b82f6', height: '4px', cursor: 'pointer' }}
          />
        </div>
      </div>

      {/* SECTION 3: CHUNKING & AI RAG CONFIGURATION (CHỈ ADMIN MỚI ĐƯỢC THIẾT LẬP) */}
      {currentUser?.role === 'ADMIN' && (
        <div style={{
          background: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: '12px',
          padding: '12px',
          boxShadow: '0 4px 12px rgba(0,0,0,0.02)',
        }}>
          <h3 style={{ fontSize: '11px', fontWeight: 800, color: '#1e293b', textTransform: 'uppercase', letterSpacing: '0.5px', display: 'flex', alignItems: 'center', gap: '6px', margin: '0 0 10px 0', borderBottom: '1px solid #f1f5f9', paddingBottom: '6px' }}>
            <Settings className="w-4 h-4 text-purple-500" />
            Cấu hình cắt nhỏ (Chunking) & Bật/Tắt AI RAG - Admin
          </h3>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '3px' }}>Chiến lược phân mảnh</label>
              <select
                value={chunkingConfig.chunk_strategy}
                onChange={(e) => setChunkingConfig((prev: any) => ({ ...prev, chunk_strategy: e.target.value }))}
                style={{
                  width: '100%', padding: '5px 8px',
                  background: '#f8fafc', border: '1px solid #e2e8f0',
                  borderRadius: '6px', fontSize: '10px', color: '#1e293b', outline: 'none',
                }}
              >
                <option value="heading">Heading Strategy (Chia theo Tiêu đề)</option>
                <option value="fixed">Fixed Character Strategy (Cắt kích thước cố định)</option>
              </select>
            </div>

            {chunkingConfig.chunk_strategy === 'fixed' && (
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '2px' }}>Kích thước chunk (Ký tự)</label>
                  <input
                    type="number"
                    value={chunkingConfig.chunk_size}
                    onChange={(e) => setChunkingConfig((prev: any) => ({ ...prev, chunk_size: parseInt(e.target.value) || 1000 }))}
                    style={{
                      width: '100%', padding: '5px 8px',
                      background: '#f8fafc', border: '1px solid #e2e8f0',
                      borderRadius: '6px', fontSize: '10px', color: '#1e293b', outline: 'none',
                    }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '8px', fontWeight: 700, color: '#94a3b8', textTransform: 'uppercase', marginBottom: '2px' }}>Chồng lặp overlap (Ký tự)</label>
                  <input
                    type="number"
                    value={chunkingConfig.chunk_overlap}
                    onChange={(e) => setChunkingConfig((prev: any) => ({ ...prev, chunk_overlap: parseInt(e.target.value) || 200 }))}
                    style={{
                      width: '100%', padding: '5px 8px',
                      background: '#f8fafc', border: '1px solid #e2e8f0',
                      borderRadius: '6px', fontSize: '10px', color: '#1e293b', outline: 'none',
                    }}
                  />
                </div>
              </div>
            )}

            {/* TOGGLE LLM AI RAG IMPORT */}
            <div style={{
              background: chunkingConfig.use_ai_rag !== false
                ? 'linear-gradient(135deg, #f0fdf4 0%, #dcfce7 100%)'
                : 'linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%)',
              border: `1.5px solid ${chunkingConfig.use_ai_rag !== false ? '#86efac' : '#fdba74'}`,
              borderRadius: '10px',
              padding: '10px 12px',
              marginTop: '2px',
              transition: 'all 0.3s ease',
            }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '6px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{ fontSize: '14px' }}>{chunkingConfig.use_ai_rag !== false ? '🧠' : '⚡'}</span>
                  <div>
                    <span style={{ fontSize: '10px', fontWeight: 800, color: '#1e293b', display: 'block' }}>
                      LLM & AI RAG khi nhập liệu
                    </span>
                    <span style={{
                      display: 'inline-block',
                      fontSize: '7px',
                      fontWeight: 800,
                      padding: '1px 5px',
                      borderRadius: '4px',
                      marginTop: '1px',
                      background: chunkingConfig.use_ai_rag !== false ? '#bbf7d0' : '#fed7aa',
                      color: chunkingConfig.use_ai_rag !== false ? '#15803d' : '#c2410c',
                      textTransform: 'uppercase',
                      letterSpacing: '0.4px',
                    }}>
                      {chunkingConfig.use_ai_rag !== false ? '● ĐANG BẬT' : '○ ĐÃ TẮT'}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  id="llm-import-toggle"
                  onClick={() => {
                    const newVal = chunkingConfig.use_ai_rag === false ? true : false;
                    setChunkingConfig((prev: any) => ({ ...prev, use_ai_rag: newVal }));
                  }}
                  style={{
                    position: 'relative',
                    width: '40px',
                    height: '22px',
                    borderRadius: '11px',
                    border: 'none',
                    cursor: 'pointer',
                    background: chunkingConfig.use_ai_rag !== false
                      ? 'linear-gradient(135deg, #22c55e, #16a34a)'
                      : '#cbd5e1',
                    transition: 'background 0.3s ease',
                    boxShadow: chunkingConfig.use_ai_rag !== false
                      ? '0 0 10px rgba(34, 197, 94, 0.4)'
                      : '0 1px 3px rgba(0,0,0,0.1)',
                    flexShrink: 0,
                    padding: 0,
                  }}
                >
                  <span style={{
                    position: 'absolute',
                    top: '3px',
                    left: chunkingConfig.use_ai_rag !== false ? '21px' : '3px',
                    width: '16px',
                    height: '16px',
                    borderRadius: '50%',
                    background: '#fff',
                    transition: 'left 0.25s ease',
                    boxShadow: '0 1px 4px rgba(0,0,0,0.2)',
                    display: 'block',
                  }} />
                </button>
              </div>

              <div style={{
                fontSize: '8.5px',
                color: chunkingConfig.use_ai_rag !== false ? '#166534' : '#9a3412',
                lineHeight: 1.45,
                borderTop: `1px solid ${chunkingConfig.use_ai_rag !== false ? '#bbf7d0' : '#fed7aa'}`,
                paddingTop: '5px',
                marginTop: '2px',
              }}>
                {chunkingConfig.use_ai_rag !== false ? (
                  <>
                    ✅ <strong>Đang bật:</strong> Khi thầy cô tải lên giáo án, hệ thống sẽ tự động chạy AI để phân tích, tạo embedding vector, trích xuất từ khóa và đồng bộ Obsidian Vault.
                  </>
                ) : (
                  <>
                    ⚠️ <strong>Đã tắt:</strong> Khi tải lên, hệ thống <strong>chỉ lưu file</strong> — không chạy LLM, không tạo embedding, không xử lý ngầm. Phù hợp máy chủ yếu. Tắt chat AI RAG bên dưới nếu cần.
                  </>
                )}
              </div>
            </div>

            <button
              type="button"
              onClick={() => handleSaveChunkingConfig(chunkingConfig)}
              disabled={savingConfig}
              style={{
                width: '100%',
                padding: '7px',
                background: savingConfig
                  ? '#e2e8f0'
                  : chunkingConfig.use_ai_rag !== false
                    ? 'linear-gradient(135deg, #22c55e, #16a34a)'
                    : 'linear-gradient(135deg, #f97316, #ea580c)',
                color: savingConfig ? '#94a3b8' : '#fff',
                fontWeight: 800,
                borderRadius: '8px',
                border: 'none',
                fontSize: '10px',
                cursor: savingConfig ? 'not-allowed' : 'pointer',
                marginTop: '4px',
                boxShadow: savingConfig ? 'none' : '0 2px 8px rgba(0,0,0,0.15)',
                transition: 'all 0.2s ease',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '4px',
              }}
              onMouseEnter={e => { if (!savingConfig) (e.currentTarget as HTMLElement).style.opacity = '0.9'; }}
              onMouseLeave={e => { (e.currentTarget as HTMLElement).style.opacity = '1'; }}
            >
              {savingConfig ? (
                <>
                  <div style={{ width: '10px', height: '10px', border: '2px solid #94a3b8', borderTop: '2px solid transparent', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
                  Đang lưu...
                </>
              ) : (
                <>
                  {chunkingConfig.use_ai_rag !== false ? '💾 Lưu cấu hình (AI BẬT)' : '💾 Lưu cấu hình (AI TẮT)'}
                </>
              )}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
