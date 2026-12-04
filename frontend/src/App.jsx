import { useEffect, useMemo, useRef, useState } from 'react';
import {
  BookmarkPlus,
  Check,
  ChevronDown,
  ChevronRight,
  ChevronsRight,
  Copy,
  Download,
  Eye,
  FileText,
  LayoutGrid,
  Lock,
  Pencil,
  Plus,
  Sparkles,
  Cloud,
  X,
} from 'lucide-react';
import {
  createSkill,
  deleteFile,
  deleteSkill,
  draftSkillFromChat,
  exportResult,
  fetchHealth,
  fetchSkills,
  previewMask,
  sendChat,
  updateSkill,
  uploadFiles,
} from './api';
import MarkdownRenderer from './components/MarkdownRenderer';
import Sidebar from './components/Sidebar';
import {
  ExamplesModal,
  KnowledgeModal,
  MaskPreviewModal,
  SecurityModal,
  SkillEditorModal,
  SkillsModal,
  TASK_EXAMPLES,
} from './components/Modals';

const STORAGE_KEY = 'company_ai_chats_v1';

function createEmptyChat(tab = 'chat') {
  return {
    id: `chat_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    title: tab === 'tasks' ? 'Новая задача' : 'Новый чат',
    tab,
    skillId: null,
    messages: [],
    updatedAt: Date.now(),
  };
}

function loadSavedChats() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [skills, setSkills] = useState([]);
  const [mode, setMode] = useState('auto');
  const [maskAmounts, setMaskAmounts] = useState(true);

  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [workspaceTab, setWorkspaceTab] = useState('chat');
  const [activeModal, setActiveModal] = useState(null); // 'knowledge' | 'skills' | 'security' | 'examples' | null
  const [skillEditor, setSkillEditor] = useState(null); // { mode: 'create' | 'edit', skill?: object } | null

  const [chats, setChats] = useState(() => {
    const saved = loadSavedChats();
    return saved.length > 0 ? saved : [createEmptyChat('chat')];
  });
  const [activeChatId, setActiveChatId] = useState(() => {
    const saved = loadSavedChats();
    return saved.length > 0 ? saved[0].id : null;
  });

  // Ensure activeChatId points to a valid chat
  const activeChat = useMemo(() => {
    return chats.find((c) => c.id === activeChatId) || chats[0];
  }, [chats, activeChatId]);

  useEffect(() => {
    if (activeChat && activeChat.id !== activeChatId) {
      setActiveChatId(activeChat.id);
    }
  }, [activeChat, activeChatId]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(chats.slice(0, 30)));
    } catch {
      // ignore quota errors
    }
  }, [chats]);

  const [files, setFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef(null);

  const [prompt, setPrompt] = useState('');
  const [sending, setSending] = useState(false);
  const [maskPreview, setMaskPreview] = useState(null);
  const [copiedIdx, setCopiedIdx] = useState(null);

  const scrollRef = useRef(null);
  const textareaRef = useRef(null);
  const [showScrollDown, setShowScrollDown] = useState(false);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => {});
    fetchSkills().then(setSkills).catch(() => {});
  }, []);

  const selectedSkill = useMemo(() => {
    if (!activeChat?.skillId) return null;
    return skills.find((s) => s.id === activeChat.skillId) || null;
  }, [activeChat, skills]);

  const messages = activeChat?.messages || [];

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [prompt]);

  // Scroll to bottom when new message arrives
  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [messages.length, sending]);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollDown(distanceFromBottom > 140);
  };

  const scrollToBottom = () => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  };

  const updateActiveChat = (updater) => {
    setChats((prev) =>
      prev.map((c) => (c.id === activeChat.id ? updater(c) : c))
    );
  };

  const handleNewChat = () => {
    // If current chat is already empty, just reuse it
    if (activeChat && activeChat.messages.length === 0) {
      updateActiveChat((c) => ({ ...c, skillId: null, tab: workspaceTab }));
      setPrompt('');
      return;
    }
    const fresh = createEmptyChat(workspaceTab);
    setChats((prev) => [fresh, ...prev]);
    setActiveChatId(fresh.id);
    setPrompt('');
  };

  const handleChangeWorkspaceTab = (tab) => {
    setWorkspaceTab(tab);
    if (activeChat && activeChat.messages.length === 0) {
      updateActiveChat((c) => ({
        ...c,
        tab,
        title: tab === 'tasks' ? 'Новая задача' : 'Новый чат',
      }));
    }
  };

  const handleSelectChat = (chatId) => {
    setActiveChatId(chatId);
    const target = chats.find((c) => c.id === chatId);
    if (target?.tab) setWorkspaceTab(target.tab);
    if (window.innerWidth <= 900) setSidebarCollapsed(true);
  };

  const handleDeleteChat = (chatId) => {
    setChats((prev) => {
      const filtered = prev.filter((c) => c.id !== chatId);
      if (filtered.length === 0) {
        const fresh = createEmptyChat(workspaceTab);
        setActiveChatId(fresh.id);
        return [fresh];
      }
      if (chatId === activeChatId) {
        setActiveChatId(filtered[0].id);
      }
      return filtered;
    });
  };

  const handleFilesSelected = async (fileList) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    try {
      const parsed = await uploadFiles(Array.from(fileList));
      setFiles((prev) => [...prev, ...parsed]);
    } catch (err) {
      alert('Ошибка чтения файла: ' + (err?.response?.data?.detail || err.message));
    } finally {
      setUploading(false);
    }
  };

  const handleRemoveFile = async (fid) => {
    setFiles((prev) => prev.filter((f) => f.file_id !== fid));
    try {
      await deleteFile(fid);
    } catch {
      // ignore
    }
  };

  const handleSelectSkill = (skill) => {
    const nextSkillId = selectedSkill?.id === skill.id ? null : skill.id;
    updateActiveChat((c) => ({ ...c, skillId: nextSkillId }));
    if (nextSkillId && !prompt.trim() && skill.default_user_prompt) {
      setPrompt(skill.default_user_prompt);
    }
  };

  const handleSaveSkill = async ({ isEdit, originalId, payload }) => {
    const saved = isEdit
      ? await updateSkill(originalId, payload)
      : await createSkill(payload);
    const refreshed = await fetchSkills();
    setSkills(refreshed);
    if (!isEdit && saved?.id) {
      updateActiveChat((c) => ({ ...c, skillId: saved.id }));
    }
    return saved;
  };

  const handleDeleteSkill = async (skillId) => {
    await deleteSkill(skillId);
    const refreshed = await fetchSkills();
    setSkills(refreshed);
    setChats((prev) =>
      prev.map((c) => (c.skillId === skillId ? { ...c, skillId: null } : c))
    );
  };

  const handleCreateSkillFromChat = async (upToIndex = null) => {
    if (sending) return;
    const slice =
      upToIndex !== null ? messages.slice(0, upToIndex + 1) : messages;
    const historyForApi = slice.map((m) => ({ role: m.role, content: m.content }));
    setSending(true);
    try {
      const res = await draftSkillFromChat({
        prompt: '',
        history: historyForApi,
        mode,
        maskAmounts,
      });
      setSkillEditor({ mode: 'create', skill: res.draft });
    } catch (err) {
      alert('Не удалось создать скил из чата: ' + (err?.response?.data?.detail || err.message));
    } finally {
      setSending(false);
    }
  };

  const handlePickExample = (ex) => {
    updateActiveChat((c) => ({ ...c, skillId: ex.skillId || null }));
    setPrompt(ex.prompt);
    textareaRef.current?.focus();
  };

  const handlePreviewMask = async () => {
    try {
      const data = await previewMask({
        prompt,
        fileIds: files.map((f) => f.file_id),
        maskAmounts,
      });
      setMaskPreview(data);
    } catch (err) {
      alert('Ошибка предпросмотра: ' + err.message);
    }
  };

  const handleCopy = async (text, idx) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1600);
    } catch {
      // ignore
    }
  };

  const handleSend = async () => {
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || sending) return;

    const targetChatId = activeChat.id;
    const userMsg = { role: 'user', content: cleanPrompt };
    const historyForApi = messages.map((m) => ({ role: m.role, content: m.content }));
    const autoTitle =
      messages.length === 0
        ? cleanPrompt.slice(0, 46) + (cleanPrompt.length > 46 ? '...' : '')
        : activeChat.title;

    setChats((prev) =>
      prev.map((c) =>
        c.id === targetChatId
          ? {
              ...c,
              title: autoTitle,
              messages: [...c.messages, userMsg],
              updatedAt: Date.now(),
            }
          : c
      )
    );

    setPrompt('');
    setSending(true);

    const skillCmdMatch = cleanPrompt.match(/^\/(?:skill|скил)(?:\s+([\s\S]*))?$/i);
    if (skillCmdMatch) {
      const skillDesc = (skillCmdMatch[1] || '').trim();
      try {
        const res = await draftSkillFromChat({
          prompt: skillDesc,
          history: historyForApi,
          mode,
          maskAmounts,
        });
        const d = res.draft;
        const summaryMd = [
          `### Черновик нового скила: **${d.name}**`,
          d.description ? `> ${d.description}` : '',
          `- **ID:** \`${d.id}\``,
          `- **Чувствительность:** \`${d.security_level}\` · **Контур:** \`${d.recommended_mode}\``,
          d.default_user_prompt ? `- **Шаблон запроса:** ${d.default_user_prompt}` : '',
          `\n**Системный промпт:**\n\`\`\`\n${d.system_prompt}\n\`\`\``,
        ]
          .filter(Boolean)
          .join('\n');

        setChats((prev) =>
          prev.map((c) =>
            c.id === targetChatId
              ? {
                  ...c,
                  messages: [
                    ...c.messages,
                    {
                      role: 'assistant',
                      content: summaryMd,
                      skillDraft: d,
                    },
                  ],
                  updatedAt: Date.now(),
                }
              : c
          )
        );
      } catch (err) {
        setChats((prev) =>
          prev.map((c) =>
            c.id === targetChatId
              ? {
                  ...c,
                  messages: [
                    ...c.messages,
                    {
                      role: 'assistant',
                      content:
                        'Не удалось собрать скил из чата: ' +
                        (err?.response?.data?.detail || err.message),
                      isError: true,
                    },
                  ],
                  updatedAt: Date.now(),
                }
              : c
          )
        );
      } finally {
        setSending(false);
      }
      return;
    }

    try {
      const res = await sendChat({
        prompt: cleanPrompt,
        mode,
        skillId: selectedSkill?.id,
        fileIds: files.map((f) => f.file_id),
        history: historyForApi,
        maskAmounts,
      });

      setChats((prev) =>
        prev.map((c) =>
          c.id === targetChatId
            ? {
                ...c,
                messages: [
                  ...c.messages,
                  { role: 'assistant', content: res.answer, meta: res },
                ],
                updatedAt: Date.now(),
              }
            : c
        )
      );
    } catch (err) {
      setChats((prev) =>
        prev.map((c) =>
          c.id === targetChatId
            ? {
                ...c,
                messages: [
                  ...c.messages,
                  {
                    role: 'assistant',
                    content:
                      'Ошибка выполнения запроса: ' +
                      (err?.response?.data?.detail || err.message),
                    isError: true,
                  },
                ],
                updatedAt: Date.now(),
              }
            : c
        )
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="app-shell">
      {!sidebarCollapsed && (
        <div
          className="mobile-overlay"
          onClick={() => setSidebarCollapsed(true)}
        />
      )}

      <Sidebar
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed(true)}
        workspaceTab={workspaceTab}
        onChangeWorkspaceTab={handleChangeWorkspaceTab}
        onNewChat={handleNewChat}
        onOpenModal={setActiveModal}
        filesCount={files.length}
        skillsCount={skills.length}
        chats={chats}
        activeChatId={activeChat?.id}
        onSelectChat={handleSelectChat}
        onDeleteChat={handleDeleteChat}
        mode={mode}
        health={health}
      />

      <main
        className={`main-pane ${dragOver ? 'drag-active' : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={(e) => {
          if (e.currentTarget === e.target) setDragOver(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          handleFilesSelected(e.dataTransfer.files);
        }}
      >
        <header className="topbar">
          <div className="topbar-left">
            {sidebarCollapsed && (
              <button
                className="icon-btn"
                onClick={() => setSidebarCollapsed(false)}
                title="Открыть панель"
                aria-label="Открыть панель"
              >
                <ChevronsRight size={18} />
              </button>
            )}
            <span className="topbar-title">
              {activeChat?.title || 'Company AI'}
            </span>
          </div>

          <div className="topbar-right">
            <div className="contour-pill" role="group" aria-label="Контур безопасности">
              <button
                className={`contour-btn ${mode === 'auto' ? 'active auto' : ''}`}
                onClick={() => setMode('auto')}
                title="Авто-светофор: критичное локально, остальное обезличено в РФ"
              >
                <Sparkles size={13} />
                <span className="contour-label">Авто</span>
              </button>
              <button
                className={`contour-btn ${mode === 'local' ? 'active local' : ''}`}
                onClick={() => setMode('local')}
                title="Только локальный GPU (Ollama)"
              >
                <Lock size={13} />
                <span className="contour-label">Локально</span>
              </button>
              <button
                className={`contour-btn ${mode === 'cloud_masked' ? 'active cloud_masked' : ''}`}
                onClick={() => setMode('cloud_masked')}
                title="Облако РФ с обезличиванием 152-ФЗ"
              >
                <Cloud size={13} />
                <span className="contour-label">Облако РФ</span>
              </button>
            </div>
          </div>
        </header>

        <div className="chat-scroll" ref={scrollRef} onScroll={handleScroll}>
          <div className="chat-container">
            {messages.length === 0 ? (
              <div className="empty-hero">
                <h1>
                  {workspaceTab === 'tasks'
                    ? 'Выберите задачу или скил'
                    : 'Расскажите, что сделать'}
                </h1>
                <p>
                  Загрузите договор, таблицу или заметки. Секретные данные останутся на вашей видеокарте,
                  а общие обезличатся по 152-ФЗ перед отправкой в облако.
                </p>

                <div className="starter-grid">
                  {workspaceTab === 'tasks' && skills.length > 0
                    ? skills.map((s) => (
                        <button
                          key={s.id}
                          className="starter-card"
                          onClick={() => handleSelectSkill(s)}
                        >
                          <div className="starter-title">{s.name}</div>
                          <div className="starter-desc">{s.description}</div>
                        </button>
                      ))
                    : TASK_EXAMPLES.map((ex, i) => (
                        <button
                          key={i}
                          className="starter-card"
                          onClick={() => handlePickExample(ex)}
                        >
                          <div className="starter-title">{ex.title}</div>
                          <div className="starter-desc">{ex.desc}</div>
                        </button>
                      ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div key={idx} className={`msg-row ${m.role}`}>
                  {m.role === 'user' ? (
                    <div className="msg-bubble-user">{m.content}</div>
                  ) : (
                    <div className={`msg-assistant-body ${m.isError ? 'error' : ''}`}>
                      <MarkdownRenderer content={m.content} />
                      {m.skillDraft && (
                        <div className="msg-actions" style={{ marginTop: 10 }}>
                          <button
                            className="btn-primary"
                            onClick={async () => {
                              try {
                                const saved = await handleSaveSkill({
                                  isEdit: false,
                                  payload: m.skillDraft,
                                });
                                setChats((prev) =>
                                  prev.map((c) =>
                                    c.id === activeChat.id
                                      ? {
                                          ...c,
                                          messages: c.messages.map((msg, i) =>
                                            i === idx
                                              ? {
                                                  ...msg,
                                                  skillDraft: null,
                                                  skillSavedName: saved.name,
                                                }
                                              : msg
                                          ),
                                        }
                                      : c
                                  )
                                );
                              } catch (err) {
                                alert(
                                  'Ошибка сохранения: ' +
                                    (err?.response?.data?.detail || err.message)
                                );
                              }
                            }}
                          >
                            <Check size={14} />
                            <span>Сохранить скил</span>
                          </button>
                          <button
                            className="btn-secondary"
                            onClick={() =>
                              setSkillEditor({ mode: 'create', skill: m.skillDraft })
                            }
                          >
                            <Pencil size={14} />
                            <span>Редактировать перед сохранением</span>
                          </button>
                        </div>
                      )}
                      {m.skillSavedName && (
                        <div className="skill-saved-note">
                          Скил «{m.skillSavedName}» сохранён и выбран для чата.
                        </div>
                      )}
                      {m.meta && (
                        <div className="msg-footer">
                          <div className="msg-meta-left">
                            <span>
                              {m.meta.effective_route === 'local'
                                ? 'Локально (Ollama GPU)'
                                : 'RouterAI РФ (Обезличено)'}
                            </span>
                            <span>·</span>
                            <span>{m.meta.model}</span>
                            {m.meta.masked_count > 0 && (
                              <>
                                <span>·</span>
                                <span>Скрыто ПДн: {m.meta.masked_count}</span>
                              </>
                            )}
                            {m.meta.rag_used && (
                              <>
                                <span>·</span>
                                <span>{m.meta.rag_info}</span>
                              </>
                            )}
                            <span>·</span>
                            <span>{(m.meta.metrics.latency_ms / 1000).toFixed(1)}с</span>
                          </div>
                          <div className="msg-actions">
                            <button
                              className="action-chip"
                              onClick={() => handleCreateSkillFromChat(idx)}
                              title="Создать переиспользуемый скил из этого диалога"
                            >
                              <BookmarkPlus size={13} /> В скил
                            </button>
                            <button
                              className="action-chip"
                              onClick={() => handleCopy(m.content, idx)}
                              title="Копировать ответ"
                            >
                              {copiedIdx === idx ? <Check size={13} /> : <Copy size={13} />}
                              {copiedIdx === idx ? 'Скопировано' : 'Копировать'}
                            </button>
                            <button
                              className="action-chip"
                              onClick={() =>
                                exportResult({
                                  content: m.content,
                                  format: 'docx',
                                  title: activeChat?.title || 'Company AI',
                                })
                              }
                            >
                              <Download size={12} /> DOCX
                            </button>
                            <button
                              className="action-chip"
                              onClick={() =>
                                exportResult({
                                  content: m.content,
                                  format: 'xlsx',
                                  title: activeChat?.title || 'Company AI',
                                })
                              }
                            >
                              <Download size={12} /> XLSX
                            </button>
                            <button
                              className="action-chip"
                              onClick={() =>
                                exportResult({
                                  content: m.content,
                                  format: 'md',
                                  title: activeChat?.title || 'Company AI',
                                })
                              }
                            >
                              <Download size={12} /> MD
                            </button>
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ))
            )}

            {sending && (
              <div className="thinking-row">
                <span className="spinner" />
                <span>Анализирую и формирую ответ...</span>
              </div>
            )}
          </div>

          {showScrollDown && (
            <button
              className="scroll-down-btn"
              onClick={scrollToBottom}
              title="Вниз"
              aria-label="Прокрутить вниз"
            >
              <ChevronDown size={18} />
            </button>
          )}
        </div>

        <div className="composer-wrapper">
          <div className="composer-card">
            {(files.length > 0 || selectedSkill) && (
              <div className="attachments-bar">
                {selectedSkill && (
                  <span className="attach-chip skill">
                    <LayoutGrid size={12} />
                    <span className="attach-name">{selectedSkill.name}</span>
                    <button
                      className="attach-remove"
                      onClick={() =>
                        setSkillEditor({ mode: 'edit', skill: selectedSkill })
                      }
                      title="Редактировать скил"
                      aria-label="Редактировать скил"
                    >
                      <Pencil size={12} />
                    </button>
                    <button
                      className="attach-remove"
                      onClick={() =>
                        updateActiveChat((c) => ({ ...c, skillId: null }))
                      }
                      aria-label="Убрать скил"
                    >
                      <X size={13} />
                    </button>
                  </span>
                )}
                {files.map((f) => (
                  <span className="attach-chip" key={f.file_id} title={f.summary_info}>
                    <FileText size={12} color="var(--text-secondary)" />
                    <span className="attach-name">{f.filename}</span>
                    <span className={`risk-badge ${f.security_scan.level}`}>
                      {f.security_scan.level === 'red'
                        ? 'Секретно'
                        : f.security_scan.level === 'yellow'
                        ? 'ПДн'
                        : 'Общее'}
                    </span>
                    <button
                      className="attach-remove"
                      onClick={() => handleRemoveFile(f.file_id)}
                      aria-label="Удалить файл"
                    >
                      <X size={13} />
                    </button>
                  </span>
                ))}
              </div>
            )}

            <textarea
              ref={textareaRef}
              className="composer-input"
              rows={1}
              placeholder={
                uploading
                  ? 'Загружаю и проверяю файлы...'
                  : 'Расскажите, что сделать (или /скил <описание> для создания скила)'
              }
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
            />

            <div className="composer-toolbar">
              <div className="composer-tools-left">
                <button
                  className="tool-circle-btn"
                  onClick={() => fileInputRef.current?.click()}
                  title="Прикрепить файлы (PDF, DOCX, XLSX, CSV, TXT, аудио)"
                  aria-label="Прикрепить файлы"
                >
                  <Plus size={18} />
                </button>
                <button
                  className="tool-circle-btn"
                  onClick={() => setActiveModal('skills')}
                  title="Выбрать скил / сценарий"
                  aria-label="Выбрать скил"
                >
                  <LayoutGrid size={16} />
                </button>
                <button
                  className="tool-pill-btn"
                  onClick={handlePreviewMask}
                  title="Посмотреть, что уйдёт в облако после обезличивания"
                >
                  <Eye size={14} />
                  <span>Маска 152-ФЗ</span>
                </button>
              </div>

              <div className="composer-tools-right">
                <button
                  className="send-circle-btn"
                  onClick={handleSend}
                  disabled={sending || !prompt.trim()}
                  title="Отправить (Enter)"
                  aria-label="Отправить"
                >
                  <ChevronRight size={18} />
                </button>
              </div>
            </div>
          </div>

          <div className="composer-disclaimer">
            Проверяйте действия ИИ: он может ошибаться. Конфиденциальные данные защищены контуром Company AI.
          </div>

          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.docx,.xlsx,.xlsm,.csv,.txt,.md,.json,.yaml,.yml,.mp3,.wav,.ogg,.m4a,.flac,.webm"
            style={{ display: 'none' }}
            onChange={(e) => {
              handleFilesSelected(e.target.files);
              e.target.value = '';
            }}
          />
        </div>
      </main>

      {activeModal === 'knowledge' && (
        <KnowledgeModal
          onClose={() => setActiveModal(null)}
          files={files}
          uploading={uploading}
          onSelectFilesClick={() => fileInputRef.current?.click()}
          onDropFiles={handleFilesSelected}
          onRemoveFile={handleRemoveFile}
        />
      )}

      {activeModal === 'skills' && (
        <SkillsModal
          onClose={() => setActiveModal(null)}
          skills={skills}
          selectedSkill={selectedSkill}
          onSelectSkill={handleSelectSkill}
          onCreateSkill={() => setSkillEditor({ mode: 'create', skill: null })}
          onEditSkill={(skill) => setSkillEditor({ mode: 'edit', skill })}
        />
      )}

      {skillEditor && (
        <SkillEditorModal
          editorState={skillEditor}
          onClose={() => setSkillEditor(null)}
          onSave={handleSaveSkill}
          onDelete={handleDeleteSkill}
          securityMode={mode}
          maskAmounts={maskAmounts}
          chatHistory={messages.map((m) => ({ role: m.role, content: m.content }))}
        />
      )}

      {activeModal === 'security' && (
        <SecurityModal
          onClose={() => setActiveModal(null)}
          mode={mode}
          onChangeMode={setMode}
          maskAmounts={maskAmounts}
          onChangeMaskAmounts={setMaskAmounts}
          health={health}
          onOpenMaskPreview={handlePreviewMask}
        />
      )}

      {activeModal === 'examples' && (
        <ExamplesModal
          onClose={() => setActiveModal(null)}
          onPickExample={handlePickExample}
        />
      )}

      <MaskPreviewModal
        maskPreview={maskPreview}
        onClose={() => setMaskPreview(null)}
      />
    </div>
  );
}
