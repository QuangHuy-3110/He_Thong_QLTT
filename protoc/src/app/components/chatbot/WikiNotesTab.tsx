import React from 'react';
import { FolderOpen, BookOpen } from 'lucide-react';

interface WikiNotesTabProps {
  isMobile: boolean;
  selectedObsidianNote: any;
  setSelectedObsidianNote: (note: any) => void;
  currentNotes: any[];
  wikiFilterMode: 'lesson' | 'select' | 'all';
  setWikiFilterMode: (mode: 'lesson' | 'select' | 'all') => void;
  selectedWikiLessonId: number | null;
  setSelectedWikiLessonId: (id: number | null) => void;
  fetchSelectedWikiLessonNotes: (lessonId: number) => void;
  wikiSearchQuery: string;
  setWikiSearchQuery: (query: string) => void;
  fetchNoteContent: (note: any) => void;
  parsedSubject: string | null;
  checkHasEditPermission: () => boolean;
  isEditingWiki: boolean;
  setIsEditingWiki: (editing: boolean) => void;
  wikiEditText: string;
  setWikiEditText: (text: string) => void;
  handleSaveWikiNote: () => void;
  savingWiki: boolean;
  obsidianNoteContent: string;
  handleRegenerateWikiNote: () => void;
  regeneratingWiki: boolean;
  handleFetchWikiHistory: () => void;
  loadingNote: boolean;
  renderWikiContent: (contentStr: string) => React.ReactNode;
  cleanContentStr: (content: string) => string;
  focusLessonId: number | null;
  setFocusLessonId: (id: number | null) => void;
  lessonPlans: any[];
  fetchObsidianLessonNotes: (lessonId: number) => void;
  loadingNotesList: boolean;
  handleCreateWikiNote: (name: string, description: string, targetLessonId: number) => Promise<boolean>;
  handleDeleteWikiNote: () => void;
}

interface LessonSearchComboboxProps {
  lessonPlans: any[];
  selectedId: number | null;
  onSelectLesson: (id: number) => void;
}

const LessonSearchCombobox: React.FC<LessonSearchComboboxProps> = ({ lessonPlans, selectedId, onSelectLesson }) => {
  const [query, setQuery] = React.useState('');
  const [isOpen, setIsOpen] = React.useState(false);

  const selectedItem = React.useMemo(() => {
    return (lessonPlans || []).find((lp: any) => lp.id === selectedId) || null;
  }, [lessonPlans, selectedId]);

  const filtered = React.useMemo(() => {
    if (!query.trim()) return lessonPlans || [];
    const q = query.toLowerCase().trim();
    return (lessonPlans || []).filter((lp: any) => lp.title && lp.title.toLowerCase().includes(q));
  }, [lessonPlans, query]);

  return (
    <div style={{ marginBottom: '8px', position: 'relative' }}>
      <input
        type="text"
        value={isOpen ? query : (selectedItem ? `📖 ${selectedItem.title}` : query)}
        placeholder="🔍 Gõ tên bài giảng để tìm & chọn..."
        onFocus={() => { setIsOpen(true); setQuery(''); }}
        onChange={(e) => { setQuery(e.target.value); setIsOpen(true); }}
        onBlur={() => setTimeout(() => setIsOpen(false), 200)}
        style={{
          width: '100%',
          background: '#ffffff',
          border: '1px solid #3b82f6',
          borderRadius: '6px',
          padding: '5px 8px',
          fontSize: '9.5px',
          color: '#1d4ed8',
          fontWeight: 700,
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
          maxHeight: '180px',
          overflowY: 'auto',
          background: '#ffffff',
          border: '1px solid #94a3b8',
          borderRadius: '8px',
          boxShadow: '0 8px 20px rgba(0,0,0,0.18)',
          zIndex: 9999,
          display: 'flex',
          flexDirection: 'column'
        }}>
          {filtered.length === 0 ? (
            <div style={{ padding: '10px', fontSize: '11px', color: '#94a3b8', fontStyle: 'italic' }}>
              Không tìm thấy bài giảng nào
            </div>
          ) : (
            filtered.map((lp: any) => (
              <div
                key={lp.id}
                onMouseDown={() => {
                  onSelectLesson(lp.id);
                  setQuery(lp.title);
                  setIsOpen(false);
                }}
                style={{
                  padding: '8px 10px',
                  fontSize: '11px',
                  lineHeight: '1.4',
                  color: selectedId === lp.id ? '#1d4ed8' : '#334155',
                  fontWeight: selectedId === lp.id ? 700 : 500,
                  background: selectedId === lp.id ? '#eff6ff' : '#ffffff',
                  cursor: 'pointer',
                  borderBottom: '1px solid #f1f5f9',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                  flexShrink: 0
                }}
                onMouseEnter={e => { (e.currentTarget as HTMLElement).style.background = '#f1f5f9'; }}
                onMouseLeave={e => { (e.currentTarget as HTMLElement).style.background = selectedId === lp.id ? '#eff6ff' : '#ffffff'; }}
              >
                📖 {lp.title}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
};

export default function WikiNotesTab({
  isMobile,
  selectedObsidianNote,
  setSelectedObsidianNote,
  currentNotes,
  wikiFilterMode,
  setWikiFilterMode,
  selectedWikiLessonId,
  setSelectedWikiLessonId,
  fetchSelectedWikiLessonNotes,
  wikiSearchQuery,
  setWikiSearchQuery,
  fetchNoteContent,
  parsedSubject,
  checkHasEditPermission,
  isEditingWiki,
  setIsEditingWiki,
  wikiEditText,
  setWikiEditText,
  handleSaveWikiNote,
  savingWiki,
  obsidianNoteContent,
  handleRegenerateWikiNote,
  regeneratingWiki,
  handleFetchWikiHistory,
  loadingNote,
  renderWikiContent,
  cleanContentStr,
  focusLessonId,
  setFocusLessonId,
  lessonPlans,
  fetchObsidianLessonNotes,
  loadingNotesList,
  handleCreateWikiNote,
  handleDeleteWikiNote,
}: WikiNotesTabProps) {
  const [showAddModal, setShowAddModal] = React.useState(false);
  const [newConceptName, setNewConceptName] = React.useState('');
  const [newConceptDesc, setNewConceptDesc] = React.useState('');
  const [submittingAdd, setSubmittingAdd] = React.useState(false);

  const activeLessonForAdd = wikiFilterMode === 'lesson' 
    ? lessonPlans.find(l => l.id === focusLessonId) 
    : wikiFilterMode === 'select' 
      ? lessonPlans.find(l => l.id === selectedWikiLessonId) 
      : null;

  const canAddWikiNote = !!activeLessonForAdd && checkHasEditPermission();
  return (
    <div style={{ flexGrow: 1, display: 'flex', overflow: 'hidden', height: '100%', minHeight: 0 }}>
      {/* Left Side: Wiki Notes List */}
      {(!isMobile || !selectedObsidianNote) && (
        <div style={{
          width: isMobile ? '100%' : '35%',
          borderRight: isMobile ? 'none' : '1px solid #e2e8f0',
          background: '#f8fafc',
          display: 'flex',
          flexDirection: 'column',
          overflow: 'hidden',
        }}>
          <div style={{ padding: '12px 10px', borderBottom: '1px solid #e2e8f0', flexShrink: 0 }}>
            <h3 style={{ fontSize: '10px', fontWeight: 850, color: '#475569', textTransform: 'uppercase', letterSpacing: '0.5px', margin: '0 0 8px 0', display: 'flex', alignItems: 'center', gap: '5px' }}>
              <FolderOpen className="w-4 h-4 text-blue-500" /> Tài liệu RAG ({currentNotes.length})
            </h3>
            
            {/* 3 Sub-tabs: Bài giảng này - Chọn bài giảng - Toàn hệ thống */}
            <div style={{
              display: 'grid',
              gridTemplateColumns: focusLessonId ? '1fr 1fr 1fr' : '1fr 1fr',
              background: '#f1f5f9',
              padding: '2px',
              borderRadius: '6px',
              marginBottom: '8px'
            }}>
              {focusLessonId && (
                <button
                  type="button"
                  onClick={() => {
                    setWikiFilterMode('lesson');
                    setSelectedObsidianNote(null);
                  }}
                  style={{
                    padding: '5px 2px',
                    borderRadius: '4px',
                    border: 'none',
                    fontSize: '9px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    background: wikiFilterMode === 'lesson' ? '#fff' : 'transparent',
                    color: wikiFilterMode === 'lesson' ? '#3b82f6' : '#64748b',
                    boxShadow: wikiFilterMode === 'lesson' ? '0 1px 2px rgba(0,0,0,0.05)' : 'none',
                    transition: 'all 0.15s',
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis'
                  }}
                  title="Xem ghi chú của bài giảng đang chọn"
                >
                  Bài giảng này
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  setWikiFilterMode('select');
                  setSelectedObsidianNote(null);
                }}
                style={{
                  padding: '5px 2px',
                  borderRadius: '4px',
                  border: 'none',
                  fontSize: '9px',
                  fontWeight: 700,
                  cursor: 'pointer',
                  background: wikiFilterMode === 'select' ? '#fff' : 'transparent',
                  color: wikiFilterMode === 'select' ? '#3b82f6' : '#64748b',
                  boxShadow: wikiFilterMode === 'select' ? '0 1px 2px rgba(0,0,0,0.05)' : 'none',
                  transition: 'all 0.15s',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis'
                }}
                title="Chọn bài giảng bất kỳ trong danh sách"
              >
                Chọn bài giảng
              </button>
              <button
                type="button"
                onClick={() => {
                  setWikiFilterMode('all');
                  setSelectedObsidianNote(null);
                }}
                style={{
                  padding: '5px 2px',
                  borderRadius: '4px',
                  border: 'none',
                  fontSize: '9px',
                  fontWeight: 700,
                  cursor: 'pointer',
                  background: wikiFilterMode === 'all' ? '#fff' : 'transparent',
                  color: wikiFilterMode === 'all' ? '#3b82f6' : '#64748b',
                  boxShadow: wikiFilterMode === 'all' ? '0 1px 2px rgba(0,0,0,0.05)' : 'none',
                  transition: 'all 0.15s',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis'
                }}
                title="Xem tất cả ghi chú trong CSDL"
              >
                Toàn hệ thống
              </button>
            </div>

            {/* Sub-tab 2: Bộ chọn và tìm kiếm bài giảng cụ thể */}
            {wikiFilterMode === 'select' && (
              <LessonSearchCombobox
                lessonPlans={lessonPlans}
                selectedId={selectedWikiLessonId}
                onSelectLesson={(id) => {
                  setSelectedWikiLessonId(id);
                  fetchSelectedWikiLessonNotes(id);
                }}
              />
            )}

            {/* Real-time Search input & Add Button */}
            <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
              <div style={{ position: 'relative', flex: 1 }}>
                <input
                  type="text"
                  placeholder={(!selectedWikiLessonId && wikiFilterMode === 'select') ? "Vui lòng chọn bài giảng trước..." : "Tìm thực thể/ghi chú..."}
                  value={wikiSearchQuery}
                  disabled={!selectedWikiLessonId && wikiFilterMode === 'select'}
                  onChange={(e) => setWikiSearchQuery(e.target.value)}
                  style={{
                    width: '100%',
                    padding: '6px 10px 6px 28px',
                    fontSize: '11px',
                    borderRadius: '6px',
                    border: '1px solid #cbd5e1',
                    background: (!selectedWikiLessonId && wikiFilterMode === 'select') ? '#f1f5f9' : '#ffffff',
                    color: '#334155',
                    outline: 'none',
                    transition: 'all 0.15s'
                  }}
                />
                <span style={{ position: 'absolute', left: '8px', top: '50%', transform: 'translateY(-50%)', fontSize: '11px', pointerEvents: 'none' }}>🔍</span>
                {wikiSearchQuery && (
                  <button
                    type="button"
                    onClick={() => setWikiSearchQuery('')}
                    style={{
                      position: 'absolute',
                      right: '8px',
                      top: '50%',
                      transform: 'translateY(-50%)',
                      border: 'none',
                      background: 'none',
                      color: '#94a3b8',
                      cursor: 'pointer',
                      fontSize: '10px',
                      padding: 0
                    }}
                  >
                    ✕
                  </button>
                )}
              </div>
              {canAddWikiNote && (
                <button
                  type="button"
                  onClick={() => {
                    setNewConceptName('');
                    setNewConceptDesc('');
                    setShowAddModal(true);
                  }}
                  style={{
                    padding: '6px 10px',
                    borderRadius: '6px',
                    border: 'none',
                    background: 'linear-gradient(135deg, #3b82f6 0%, #2563eb 100%)',
                    color: '#fff',
                    fontSize: '10px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                    boxShadow: '0 1px 2px rgba(37,99,235,0.2)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '3px'
                  }}
                  title={`Thêm ghi chú Wiki mới cho bài giảng '${activeLessonForAdd?.title}'`}
                >
                  ➕ Thêm
                </button>
              )}
            </div>
            
            {showAddModal && (
              <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 9999 }}>
                <div style={{ background: '#fff', padding: '20px', borderRadius: '12px', width: '90%', maxWidth: '400px', boxShadow: '0 10px 25px rgba(0,0,0,0.2)' }}>
                  <h3 style={{ margin: '0 0 16px 0', fontSize: '14px' }}>Thêm Wiki Note mới</h3>
                  <input
                    placeholder="Tên thực thể/ghi chú..."
                    value={newConceptName}
                    onChange={(e) => setNewConceptName(e.target.value)}
                    style={{ width: '100%', marginBottom: '10px', padding: '8px', borderRadius: '4px', border: '1px solid #cbd5e1', fontSize: '12px', boxSizing: 'border-box' }}
                  />
                  <textarea
                    placeholder="Nội dung mô tả (Markdown)..."
                    value={newConceptDesc}
                    onChange={(e) => setNewConceptDesc(e.target.value)}
                    rows={6}
                    style={{ width: '100%', marginBottom: '16px', padding: '8px', borderRadius: '4px', border: '1px solid #cbd5e1', fontSize: '12px', boxSizing: 'border-box', resize: 'vertical' }}
                  />
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                    <button onClick={() => setShowAddModal(false)} style={{ padding: '6px 12px', fontSize: '11px', cursor: 'pointer' }}>Hủy</button>
                    <button
                      disabled={submittingAdd || !newConceptName || !newConceptDesc}
                      onClick={async () => {
                        setSubmittingAdd(true);
                        await handleCreateWikiNote(newConceptName, newConceptDesc, activeLessonForAdd!.id);
                        setSubmittingAdd(false);
                        setShowAddModal(false);
                      }}
                      style={{ padding: '6px 12px', fontSize: '11px', background: '#3b82f6', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer' }}
                    >
                      {submittingAdd ? 'Đang tạo...' : 'Tạo ghi chú'}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
          <div style={{ flexGrow: 1, overflowY: 'auto', overscrollBehavior: 'contain', padding: '8px', display: 'flex', flexDirection: 'column', gap: '5px', position: 'relative', minHeight: '100px' }}>
            {loadingNotesList && currentNotes.length === 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', padding: '24px 8px', gap: '8px', color: '#94a3b8', fontSize: '11px' }}>
                <div className="w-5 h-5 border-2 border-blue-500 border-t-transparent rounded-full animate-spin"></div>
                <span>Đang tải tài liệu RAG...</span>
              </div>
            ) : !focusLessonId && wikiFilterMode === 'lesson' ? (
              <div style={{ padding: '24px 8px', textAlign: 'center', fontSize: '11px', color: '#94a3b8', lineHeight: 1.5 }}>
                💡 Hãy chọn một bài giảng ở danh sách ngoài để xem ghi chú tương ứng.
              </div>
            ) : !selectedWikiLessonId && wikiFilterMode === 'select' ? (
              <div style={{ padding: '24px 12px', textAlign: 'center', fontSize: '11px', color: '#64748b', lineHeight: 1.5, background: '#ffffff', borderRadius: '8px', border: '1px dashed #cbd5e1' }}>
                📖 <strong>Chưa chọn bài giảng</strong>
                <p style={{ margin: '4px 0 0 0', fontSize: '10px', color: '#94a3b8' }}>
                  Vui lòng gõ và chọn một bài giảng ở ô tìm kiếm trên để hiển thị danh sách thực thể & khái niệm RAG.
                </p>
              </div>
            ) : currentNotes.length === 0 ? (
              <div style={{ padding: '24px 8px', textAlign: 'center', fontSize: '11px', color: '#94a3b8' }}>
                Không có thực thể/ghi chú nào phù hợp.
              </div>
            ) : (
              currentNotes.map((note, nIdx) => {
                const isSelected = selectedObsidianNote?.filename === note.filename;
                return (
                  <button
                    key={nIdx}
                    type="button"
                    onClick={() => fetchNoteContent(note)}
                    style={{
                      width: '100%',
                      textAlign: 'left',
                      padding: '10px 12px',
                      background: isSelected 
                        ? 'linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%)' 
                        : '#ffffff',
                      border: isSelected ? '1px solid #bfdbfe' : '1px solid #e2e8f0',
                      borderRadius: '10px',
                      fontSize: '11.5px',
                      fontWeight: isSelected ? 700 : 500,
                      color: isSelected ? '#1e40af' : '#334155',
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '3px',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.01)',
                      transition: 'all 0.15s'
                    }}
                    onMouseEnter={e => { if (!isSelected) (e.currentTarget as HTMLElement).style.background = '#f1f5f9'; }}
                    onMouseLeave={e => { if (!isSelected) (e.currentTarget as HTMLElement).style.background = '#ffffff'; }}
                  >
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', width: '100%', display: 'block' }}>
                      📄 {note.title}
                    </span>
                    <span style={{ fontSize: '9px', color: '#94a3b8', display: 'flex', alignItems: 'center', gap: '3px' }}>
                      <span>⚡ Size:</span>
                      <strong>{(note.size / 1024).toFixed(1)} KB</strong>
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* Right Side: Premium Glassmorphic Reader */}
      {(!isMobile || selectedObsidianNote) && (
        <div style={{
          width: isMobile ? '100%' : '65%',
          display: 'flex',
          flexDirection: 'column',
          background: '#ffffff',
          height: '100%',
          overflow: 'hidden',
        }}>
          {selectedObsidianNote ? (
            <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
              {/* Reader Header */}
              <div style={{
                padding: '12px 16px',
                borderBottom: '1px solid #e2e8f0',
                background: '#f8fafc',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '8px',
                flexShrink: 0
              }}>
                {isMobile && (
                  <button
                    type="button"
                    onClick={() => setSelectedObsidianNote(null)}
                    style={{
                      marginRight: '8px',
                      padding: '5px 10px',
                      borderRadius: '8px',
                      border: '1px solid #cbd5e1',
                      background: '#fff',
                      color: '#334155',
                      fontSize: '11px',
                      fontWeight: 700,
                      cursor: 'pointer',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px'
                    }}
                  >
                    ⬅️ Danh sách
                  </button>
                )}
                <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0, flexGrow: 1 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span style={{ fontSize: '16px' }}>📖</span>
                    <h2 style={{ fontSize: '13px', fontWeight: 800, color: '#1e293b', margin: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={selectedObsidianNote.title}>
                      {selectedObsidianNote.title}
                    </h2>
                  </div>
                  {parsedSubject && (
                    <div style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '4px',
                      marginTop: '4px',
                      marginLeft: '24px',
                      fontSize: '9.5px',
                      fontWeight: 700,
                      color: '#0284c7',
                      background: '#e0f2fe',
                      padding: '2px 8px',
                      borderRadius: '9999px',
                      width: 'fit-content'
                    }}>
                      <span>📚 Môn học:</span>
                      <span>{parsedSubject}</span>
                    </div>
                  )}
                </div>

                {/* Edit & Action Controls (Chỉ hiển thị với Admin, Tác giả hoặc Quản lý thư mục) */}
                {checkHasEditPermission() && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginLeft: '12px', flexShrink: 0 }}>
                    {isEditingWiki ? (
                      <>
                        <button
                          type="button"
                          onClick={handleSaveWikiNote}
                          disabled={savingWiki}
                          style={{
                            padding: '5px 10px',
                            borderRadius: '6px',
                            border: 'none',
                            background: 'linear-gradient(135deg, #22c55e, #16a34a)',
                            color: '#fff',
                            fontSize: '10px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '3px'
                          }}
                        >
                          {savingWiki ? 'Đang lưu...' : '💾 Lưu'}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setIsEditingWiki(false);
                            setWikiEditText(obsidianNoteContent);
                          }}
                          style={{
                            padding: '5px 10px',
                            borderRadius: '6px',
                            border: '1px solid #cbd5e1',
                            background: '#fff',
                            color: '#64748b',
                            fontSize: '10px',
                            fontWeight: 700,
                            cursor: 'pointer'
                          }}
                        >
                          ❌ Hủy
                        </button>
                      </>
                    ) : (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            setWikiEditText(obsidianNoteContent);
                            setIsEditingWiki(true);
                          }}
                          style={{
                            padding: '5px 8px',
                            borderRadius: '6px',
                            border: '1px solid #cbd5e1',
                            background: '#fff',
                            color: '#475569',
                            fontSize: '10px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '2px'
                          }}
                        >
                          ✏️ Sửa
                        </button>
                        <button
                          type="button"
                          onClick={handleDeleteWikiNote}
                          style={{
                            padding: '5px 8px',
                            borderRadius: '6px',
                            border: '1px solid #fecaca',
                            background: '#fef2f2',
                            color: '#dc2626',
                            fontSize: '10px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            gap: '2px'
                          }}
                        >
                          🗑️ Xóa
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>

              {/* Content Reading Pane */}
              <div style={{
                flexGrow: 1,
                overflowY: 'auto',
                overscrollBehavior: 'contain',
                padding: '18px 24px',
                fontSize: '13px',
                lineHeight: 1.65,
                color: '#334155',
                background: '#fff',
                fontFamily: 'Inter, system-ui, -apple-system, sans-serif'
              }}>
                {loadingNote ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', height: '100%', gap: '10px' }}>
                    <div style={{ width: '28px', height: '28px', border: '3px solid #f3f3f3', borderTop: '3px solid #3b82f6', borderRadius: '50%', animation: 'spin 1s linear infinite' }} />
                    <span style={{ fontSize: '11px', color: '#94a3b8' }}>Đang nạp ghi chú Wiki...</span>
                  </div>
                ) : isEditingWiki ? (
                  <textarea
                    value={wikiEditText}
                    onChange={(e) => setWikiEditText(e.target.value)}
                    style={{
                      width: '100%',
                      height: '100%',
                      minHeight: '200px',
                      border: '1px solid #cbd5e1',
                      borderRadius: '8px',
                      padding: '12px',
                      fontSize: '12.5px',
                      lineHeight: 1.5,
                      color: '#334155',
                      fontFamily: 'monospace',
                      outline: 'none',
                      resize: 'none',
                      boxSizing: 'border-box'
                    }}
                  />
                ) : (
                  <div style={{ 
                    whiteSpace: 'pre-wrap', 
                    wordBreak: 'break-word',
                    background: 'rgba(255,255,255,0.7)',
                    backdropFilter: 'blur(8px)',
                    borderRadius: '12px',
                  }}>
                    {renderWikiContent(cleanContentStr(obsidianNoteContent))}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              height: '100%',
              textAlign: 'center',
              padding: '24px',
              background: '#ffffff'
            }}>
              <div style={{
                width: '56px', height: '56px',
                background: 'linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%)',
                borderRadius: '50%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                marginBottom: '14px',
                boxShadow: '0 4px 14px rgba(59, 130, 246, 0.08)'
              }}>
                <BookOpen className="w-6 h-6 text-blue-500" />
              </div>
              <h3 style={{ fontSize: '13.5px', fontWeight: 800, color: '#1e293b', margin: '0 0 6px 0' }}>Trình đọc WikiNotes RAG</h3>
              <p style={{ fontSize: '11px', color: '#94a3b8', maxWidth: '220px', margin: 0, lineHeight: 1.5 }}>
                Chọn một tài liệu trong danh sách bên trái để đọc nội dung ghi chú Obsidian chuẩn WikiLinks liên kết chéo tự động.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
