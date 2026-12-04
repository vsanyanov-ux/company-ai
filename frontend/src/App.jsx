import { useEffect, useRef, useState } from 'react';
import {
  Cloud,
  Cpu,
  Download,
  Eye,
  FileText,
  Lock,
  Send,
  Shield,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import {
  deleteFile,
  exportResult,
  fetchHealth,
  fetchSkills,
  previewMask,
  sendChat,
  uploadFiles,
} from './api';
import MarkdownRenderer from './components/MarkdownRenderer';

const MODES = [
  {
    id: 'auto',
    title: 'Авто-светофор',
    icon: Sparkles,
    desc: 'Критичное (паспорт, р/с, ДСП) -> локально. Остальное -> обезличивание + DeepSeek РФ.',
    activeClass: 'active-auto',
  },
  {
    id: 'local',
    title: '🔴 Локально (Ollama GPU)',
    icon: Lock,
    desc: 'Без интернета. Данные не покидают ваш ПК (qwen3.5:9b).',
    activeClass: 'active-local',
  },
  {
    id: 'cloud_masked',
    title: '🟡 Облако РФ (Обезличено)',
    icon: Cloud,
    desc: 'PII Guard заменяет ФИО/ИНН/тел на токены -> RouterAI DeepSeek -> возврат значений.',
    activeClass: 'active-cloud',
  },
];

export default function App() {
  const [health, setHealth] = useState(null);
  const [skills, setSkills] = useState([]);
  const [selectedSkill, setSelectedSkill] = useState(null);
  const [mode, setMode] = useState('auto');
  const [maskAmounts, setMaskAmounts] = useState(true);

  const [files, setFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef(null);

  const [prompt, setPrompt] = useState('');
  const [messages, setMessages] = useState([]);
  const [sending, setSending] = useState(false);

  const [maskPreview, setMaskPreview] = useState(null);

  useEffect(() => {
    fetchHealth().then(setHealth).catch(() => {});
    fetchSkills().then(setSkills).catch(() => {});
  }, []);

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
    if (selectedSkill?.id === skill.id) {
      setSelectedSkill(null);
      return;
    }
    setSelectedSkill(skill);
    if (!prompt.trim() && skill.default_user_prompt) {
      setPrompt(skill.default_user_prompt);
    }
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

  const handleSend = async () => {
    const cleanPrompt = prompt.trim();
    if (!cleanPrompt || sending) return;

    const userMsg = { role: 'user', content: cleanPrompt };
    const historyForApi = messages.map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    setPrompt('');
    setSending(true);

    try {
      const res = await sendChat({
        prompt: cleanPrompt,
        mode,
        skillId: selectedSkill?.id,
        fileIds: files.map((f) => f.file_id),
        history: historyForApi,
        maskAmounts,
      });

      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          meta: res,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: 'Ошибка выполнения запроса: ' + (err?.response?.data?.detail || err.message),
          isError: true,
        },
      ]);
    } finally {
      setSending(false);
    }
  };

  const ollamaOk = health?.diagnostics?.ollama?.ok;
  const routerOk = health?.diagnostics?.routerai?.ok;
  const gpuInfo = health?.diagnostics?.gpu?.info;

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <Shield size={20} color="#38bdf8" />
          <span>Company AI — Единое окно</span>
        </div>
        <div className="status-pills">
          <span className={`pill ${ollamaOk ? 'ok' : 'warn'}`}>
            <Cpu size={13} />
            Ollama: {ollamaOk ? health.diagnostics.ollama.target_model : 'проверка...'}
          </span>
          {gpuInfo && (
            <span className="pill ok">GPU: {gpuInfo.split(',')[0]}</span>
          )}
          <span className={`pill ${routerOk ? 'ok' : 'warn'}`}>
            <Cloud size={13} />
            RouterAI: {routerOk ? 'подключён' : 'нет ключа (.env)'}
          </span>
        </div>
      </header>

      <div className="workspace">
        <aside className="sidebar">
          <div>
            <div className="section-title">1. Контур безопасности</div>
            <div className="mode-grid">
              {MODES.map((m) => {
                const Icon = m.icon;
                const active = mode === m.id;
                return (
                  <button
                    key={m.id}
                    className={`mode-btn ${active ? m.activeClass : ''}`}
                    onClick={() => setMode(m.id)}
                  >
                    <div className="title">
                      <Icon size={14} /> {m.title}
                    </div>
                    <div className="desc">{m.desc}</div>
                  </button>
                );
              })}
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12, marginTop: 10, color: '#cbd5e1', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={maskAmounts}
                onChange={(e) => setMaskAmounts(e.target.checked)}
              />
              Маскировать суммы (руб / ₽ / USD)
            </label>
          </div>

          <div>
            <div className="section-title">2. Документы и таблицы</div>
            <div
              className={`dropzone ${dragOver ? 'dragover' : ''}`}
              onClick={() => fileInputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                handleFilesSelected(e.dataTransfer.files);
              }}
            >
              <Upload size={20} color="#38bdf8" />
              <div style={{ fontSize: 13, fontWeight: 600, marginTop: 6 }}>
                {uploading ? 'Читаю файлы...' : 'Перетащите файлы сюда'}
              </div>
              <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>
                PDF, DOCX, XLSX, CSV, TXT, MD, MP3, WAV
              </div>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept=".pdf,.docx,.xlsx,.xlsm,.csv,.txt,.md,.json,.yaml,.yml,.mp3,.wav,.ogg,.m4a,.flac,.webm"
                style={{ display: 'none' }}
                onChange={(e) => handleFilesSelected(e.target.files)}
              />
            </div>

            {files.length > 0 && (
              <div className="file-list">
                {files.map((f) => (
                  <div className="file-card" key={f.file_id}>
                    <div className="file-row">
                      <span style={{ display: 'flex', alignItems: 'center', gap: 5, fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                        <FileText size={13} /> {f.filename}
                      </span>
                      <button
                        className="btn-small"
                        onClick={() => handleRemoveFile(f.file_id)}
                        title="Удалить файл"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                    <div className="file-row" style={{ color: '#94a3b8' }}>
                      <span>{f.summary_info}</span>
                      <span className={`badge ${f.security_scan.level}`}>
                        {f.security_scan.level === 'red'
                          ? '🔴 Секретно'
                          : f.security_scan.level === 'yellow'
                          ? '🟡 ПДн/Реквизиты'
                          : '🟢 Общее'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div>
            <div className="section-title">3. Скил (Рецепт задачи)</div>
            <div className="skill-list">
              {skills.map((s) => (
                <button
                  key={s.id}
                  className={`skill-btn ${selectedSkill?.id === s.id ? 'active' : ''}`}
                  onClick={() => handleSelectSkill(s)}
                >
                  <div style={{ fontWeight: 600 }}>{s.name}</div>
                  <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2 }}>
                    {s.description}
                  </div>
                </button>
              ))}
            </div>
          </div>
        </aside>

        <main className="chat-area">
          <div className="messages">
            {messages.length === 0 ? (
              <div className="empty-state">
                <h2>Что хотите сделать?</h2>
                <p>
                  Закиньте документ или таблицу слева, выберите Скил или напишите задачу.
                  Система сама проверит данные на конфиденциальность: секретное останется на вашей видеокарте (Ollama),
                  а несекретное обезличится по 152-ФЗ и уйдёт в DeepSeek на российский сервер.
                </p>
              </div>
            ) : (
              messages.map((m, i) => (
                <div key={i} className={`msg ${m.role}`}>
                  {m.role === 'assistant' ? (
                    <MarkdownRenderer content={m.content} />
                  ) : (
                    <div>{m.content}</div>
                  )}
                  {m.meta && (
                    <div className="msg-meta">
                      <div>
                        {m.meta.effective_route === 'local' ? '🔴 Локально (Ollama GPU)' : '🟡 RouterAI РФ (Обезличено)'}
                        {' • '}
                        {m.meta.model}
                        {m.meta.masked_count > 0 && ` • Скрыто сущностей: ${m.meta.masked_count}`}
                        {m.meta.rag_used && ` • ${m.meta.rag_info}`}
                        {' • '}
                        {(m.meta.metrics.latency_ms / 1000).toFixed(1)}с
                      </div>
                      <div className="export-actions">
                        <button
                          className="btn-small"
                          onClick={() => exportResult({ content: m.content, format: 'docx', title: 'Company AI — Отчёт' })}
                        >
                          <Download size={11} /> DOCX
                        </button>
                        <button
                          className="btn-small"
                          onClick={() => exportResult({ content: m.content, format: 'xlsx', title: 'Company AI' })}
                        >
                          <Download size={11} /> XLSX
                        </button>
                        <button
                          className="btn-small"
                          onClick={() => exportResult({ content: m.content, format: 'md', title: 'Company AI — Отчёт' })}
                        >
                          <Download size={11} /> MD
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="composer">
            <div className="composer-box">
              <textarea
                placeholder="Опишите задачу (Enter — отправить, Shift+Enter — новая строка)..."
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
              />
              <button
                className="btn-secondary"
                onClick={handlePreviewMask}
                title="Посмотреть, что именно уйдёт в облако после обезличивания"
              >
                <Eye size={16} /> Маска
              </button>
              <button
                className="btn-primary"
                onClick={handleSend}
                disabled={sending || !prompt.trim()}
              >
                <Send size={16} /> {sending ? 'Думаю...' : 'Отправить'}
              </button>
            </div>
          </div>
        </main>
      </div>

      {maskPreview && (
        <div className="modal-backdrop" onClick={() => setMaskPreview(null)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <span>Предпросмотр обезличивания (что уйдёт в RouterAI)</span>
              <button className="btn-small" onClick={() => setMaskPreview(null)}>
                <X size={14} />
              </button>
            </div>
            <div className="modal-body">
              <p style={{ marginTop: 0 }}>
                Уровень риска:{' '}
                <span className={`badge ${maskPreview.scan.level}`}>
                  {maskPreview.scan.level.toUpperCase()}
                </span>{' '}
                {maskPreview.scan.reasons.join(' • ')}
              </p>
              <div style={{ fontWeight: 600, marginBottom: 6 }}>
                Заменено сущностей: {maskPreview.replacements.length}
              </div>
              {maskPreview.replacements.length > 0 && (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 12 }}>
                  {maskPreview.replacements.map((r, idx) => (
                    <span key={idx} className="pill">
                      {r.token} ← {r.original}
                    </span>
                  ))}
                </div>
              )}
              <div style={{ fontWeight: 600, marginBottom: 6 }}>Обезличенный текст:</div>
              <pre className="preview-pre">{maskPreview.masked_text || '(пусто)'}</pre>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
