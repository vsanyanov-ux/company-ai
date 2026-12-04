import { useEffect, useState } from 'react';
import {
  Check,
  Cloud,
  Cpu,
  FileText,
  Lock,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { draftSkillFromChat } from '../api';

const MODES = [
  {
    id: 'auto',
    title: 'Авто-светофор',
    icon: Sparkles,
    desc: 'Критичное (паспорт, р/с, ДСП) остаётся локально на GPU. Остальное обезличивается по 152-ФЗ и уходит в DeepSeek РФ.',
  },
  {
    id: 'local',
    title: 'Локально (Ollama GPU)',
    icon: Lock,
    desc: 'Строго без интернета. Данные не покидают ваш ПК (qwen3.5:9b).',
  },
  {
    id: 'cloud_masked',
    title: 'Облако РФ (Обезличено)',
    icon: Cloud,
    desc: 'PII Guard заменяет ФИО, ИНН и реквизиты на токены перед отправкой в RouterAI и восстанавливает их в ответе.',
  },
];

export const TASK_EXAMPLES = [
  {
    title: 'Соответствие договора и ГОСТ',
    desc: 'Сравнить коммерческое предложение, договор или СТП на противоречия и риски.',
    skillId: 'review_contract',
    prompt: 'Проверь прикреплённый документ на соответствие требованиям, выдели несоответствия, риски и спорные формулировки в виде таблицы.',
  },
  {
    title: 'Анализ таблицы и отчёта',
    desc: 'Найти аномалии, посчитать итоги и выделить ключевые показатели из Excel или CSV.',
    skillId: 'analyze_table',
    prompt: 'Проанализируй таблицу: выдели ключевые показатели, аномалии, тренды и подготовь краткую сводку.',
  },
  {
    title: 'Черновик письма заказчику',
    desc: 'Подготовить структурированный деловой ответ по входящему письму или заметкам.',
    skillId: 'draft_reply',
    prompt: 'Подготовь вежливый и чёткий черновик ответа заказчику с учётом договорённостей и сроков.',
  },
  {
    title: 'Краткая выжимка документа',
    desc: 'Собрать суть объёмного документа, протокола или аудиозаписи в тезисы и поручения.',
    skillId: 'summarize_doc',
    prompt: 'Сделай краткое резюме документа: главные выводы, цифры, сроки и список следующих шагов.',
  },
];

function ModalShell({ title, onClose, children }) {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Закрыть">
            <X size={18} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

export function KnowledgeModal({
  onClose,
  files,
  uploading,
  onSelectFilesClick,
  onDropFiles,
  onRemoveFile,
}) {
  return (
    <ModalShell title="Базы знаний и документы" onClose={onClose}>
      <div
        className="dropzone-box"
        onClick={onSelectFilesClick}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          onDropFiles(e.dataTransfer.files);
        }}
      >
        <Upload size={22} color="var(--accent)" />
        <div style={{ fontWeight: 600, marginTop: 8 }}>
          {uploading ? 'Обработка файлов...' : 'Нажмите или перетащите документы'}
        </div>
        <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 4 }}>
          Поддерживаются PDF, DOCX, XLSX, CSV, TXT, MD, JSON, YAML, MP3, WAV
        </div>
      </div>

      {files.length === 0 ? (
        <div style={{ color: 'var(--text-muted)', fontSize: 13, textAlign: 'center', padding: '12px 0' }}>
          Пока нет загруженных файлов. Они появятся здесь и будут доступны во всех запросах.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {files.map((f) => (
            <div className="list-card" key={f.file_id}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
                <FileText size={16} color="var(--text-secondary)" style={{ flexShrink: 0 }} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {f.filename}
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{f.summary_info}</div>
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
                <span className={`risk-badge ${f.security_scan.level}`}>
                  {f.security_scan.level === 'red'
                    ? 'Секретно'
                    : f.security_scan.level === 'yellow'
                    ? 'ПДн / Реквизиты'
                    : 'Общее'}
                </span>
                <button
                  className="icon-btn"
                  onClick={() => onRemoveFile(f.file_id)}
                  title="Удалить файл"
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </ModalShell>
  );
}

export function SkillsModal({
  onClose,
  skills,
  selectedSkill,
  onSelectSkill,
  onCreateSkill,
  onEditSkill,
}) {
  return (
    <ModalShell title="Скилы и сценарии" onClose={onClose}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ fontSize: 13, color: 'var(--text-secondary)', flex: 1 }}>
          Выберите готовый рецепт задачи, отредактируйте существующий или создайте новый через ИИ-чат.
        </div>
        <button
          className="btn-primary"
          onClick={() => {
            onClose();
            onCreateSkill();
          }}
        >
          <Plus size={15} />
          <span>Новый скил</span>
        </button>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {skills.map((s) => {
          const isSelected = selectedSkill?.id === s.id;
          return (
            <div
              key={s.id}
              className={`list-card-btn ${isSelected ? 'selected' : ''}`}
              role="button"
              tabIndex={0}
              onClick={() => {
                onSelectSkill(s);
                onClose();
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectSkill(s);
                  onClose();
                }
              }}
            >
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: 14 }}>{s.name}</div>
                <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 3 }}>
                  {s.description}
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                {isSelected && <Check size={16} color="var(--accent)" />}
                <button
                  className="icon-btn"
                  title="Редактировать скил"
                  aria-label={`Редактировать скил ${s.name}`}
                  onClick={(e) => {
                    e.stopPropagation();
                    onClose();
                    onEditSkill(s);
                  }}
                >
                  <Pencil size={15} />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </ModalShell>
  );
}

export function SkillEditorModal({
  editorState,
  onClose,
  onSave,
  onDelete,
  securityMode,
  maskAmounts,
  chatHistory = [],
}) {
  const isEdit = editorState?.mode === 'edit';
  const initial = editorState?.skill || {};

  const [id, setId] = useState(initial.id || '');
  const [name, setName] = useState(initial.name || '');
  const [description, setDescription] = useState(initial.description || '');
  const [securityLevel, setSecurityLevel] = useState(initial.security_level || 'auto');
  const [recommendedMode, setRecommendedMode] = useState(initial.recommended_mode || 'auto');
  const [defaultUserPrompt, setDefaultUserPrompt] = useState(initial.default_user_prompt || '');
  const [systemPrompt, setSystemPrompt] = useState(initial.system_prompt || '');

  const [aiPrompt, setAiPrompt] = useState('');
  const [generating, setGenerating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const s = editorState?.skill || {};
    setId(s.id || '');
    setName(s.name || '');
    setDescription(s.description || '');
    setSecurityLevel(s.security_level || 'auto');
    setRecommendedMode(s.recommended_mode || 'auto');
    setDefaultUserPrompt(s.default_user_prompt || '');
    setSystemPrompt(s.system_prompt || '');
    setAiPrompt('');
    setError('');
  }, [editorState]);

  if (!editorState) return null;

  const handleGenerate = async () => {
    const clean = aiPrompt.trim();
    if (!clean && chatHistory.length === 0) {
      setError('Опишите задачу для скила (например: «Проверка счетов на оплату: НДС, реквизиты и дубли»).');
      return;
    }
    setError('');
    setGenerating(true);
    try {
      const res = await draftSkillFromChat({
        prompt: clean,
        history: chatHistory,
        mode: securityMode,
        maskAmounts,
      });
      const d = res.draft || {};
      if (!isEdit && d.id) setId(d.id);
      if (d.name) setName(d.name);
      if (d.description !== undefined) setDescription(d.description);
      if (d.security_level) setSecurityLevel(d.security_level);
      if (d.recommended_mode) setRecommendedMode(d.recommended_mode);
      if (d.default_user_prompt !== undefined) setDefaultUserPrompt(d.default_user_prompt);
      if (d.system_prompt) setSystemPrompt(d.system_prompt);
    } catch (err) {
      setError('Не удалось сгенерировать скил: ' + (err?.response?.data?.detail || err.message));
    } finally {
      setGenerating(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim() || !systemPrompt.trim()) {
      setError('Заполните название и системный промпт скила.');
      return;
    }
    setError('');
    setSaving(true);
    try {
      await onSave({
        isEdit,
        originalId: initial.id,
        payload: {
          id: id.trim() || undefined,
          name: name.trim(),
          description: description.trim(),
          security_level: securityLevel,
          recommended_mode: recommendedMode,
          default_user_prompt: defaultUserPrompt.trim(),
          system_prompt: systemPrompt.trim(),
        },
      });
      onClose();
    } catch (err) {
      setError(err?.response?.data?.detail || err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteClick = async () => {
    if (!isEdit || !initial.id) return;
    if (!window.confirm(`Удалить скил «${initial.name}»?`)) return;
    setSaving(true);
    setError('');
    try {
      await onDelete(initial.id);
      onClose();
    } catch (err) {
      setError(err?.response?.data?.detail || err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalShell
      title={isEdit ? `Редактировать скил: ${initial.name}` : 'Новый скил'}
      onClose={onClose}
    >
      <div className="skill-ai-box">
        <div className="skill-ai-header">
          <Sparkles size={14} color="var(--accent)" />
          <span>{isEdit ? 'Доработать скил через ИИ-чат' : 'Создать скил через ИИ-чат'}</span>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            type="text"
            className="field-input"
            placeholder="Например: Скил для проверки счетов — ищи ошибки в НДС, БИК и дубли"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleGenerate();
              }
            }}
          />
          <button
            type="button"
            className="btn-secondary"
            onClick={handleGenerate}
            disabled={generating}
            style={{ whiteSpace: 'nowrap' }}
          >
            {generating ? 'Генерирую...' : 'Сгенерировать'}
          </button>
        </div>
      </div>

      {error && <div className="form-error">{error}</div>}

      <form onSubmit={handleSubmit} className="skill-form">
        <div className="form-grid-2">
          <label className="form-field">
            <span>Название *</span>
            <input
              type="text"
              className="field-input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Например: Проверка счёта на оплату"
              required
            />
          </label>
          <label className="form-field">
            <span>ID (латиница, опционально)</span>
            <input
              type="text"
              className="field-input"
              value={id}
              onChange={(e) => setId(e.target.value)}
              placeholder="Авто из названия"
              disabled={isEdit}
            />
          </label>
        </div>

        <label className="form-field">
          <span>Краткое описание</span>
          <input
            type="text"
            className="field-input"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Для чего нужен этот скил"
          />
        </label>

        <div className="form-grid-2">
          <label className="form-field">
            <span>Чувствительность данных</span>
            <select
              className="field-input"
              value={securityLevel}
              onChange={(e) => setSecurityLevel(e.target.value)}
            >
              <option value="auto">Авто</option>
              <option value="green">Общее (green)</option>
              <option value="yellow">ПДн / реквизиты (yellow)</option>
              <option value="red">Критично / секретно (red)</option>
            </select>
          </label>
          <label className="form-field">
            <span>Рекомендуемый контур</span>
            <select
              className="field-input"
              value={recommendedMode}
              onChange={(e) => setRecommendedMode(e.target.value)}
            >
              <option value="auto">Авто-светофор</option>
              <option value="local">Локально (Ollama GPU)</option>
              <option value="cloud_masked">Облако РФ (152-ФЗ)</option>
            </select>
          </label>
        </div>

        <label className="form-field">
          <span>Шаблон запроса (подставляется в поле ввода)</span>
          <input
            type="text"
            className="field-input"
            value={defaultUserPrompt}
            onChange={(e) => setDefaultUserPrompt(e.target.value)}
            placeholder="Например: Проверь прикреплённый счёт и выдели риски"
          />
        </label>

        <label className="form-field">
          <span>Системный промпт (инструкция для ИИ) *</span>
          <textarea
            className="field-input field-textarea"
            rows={6}
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            placeholder="Опишите роль, правила анализа и формат ответа..."
            required
          />
        </label>

        <div className="form-actions">
          {isEdit ? (
            <button
              type="button"
              className="btn-danger"
              onClick={handleDeleteClick}
              disabled={saving}
            >
              <Trash2 size={14} />
              <span>Удалить</span>
            </button>
          ) : (
            <div />
          )}
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn-secondary" onClick={onClose} disabled={saving}>
              Отмена
            </button>
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? 'Сохраняю...' : 'Сохранить скил'}
            </button>
          </div>
        </div>
      </form>
    </ModalShell>
  );
}

export function SecurityModal({
  onClose,
  mode,
  onChangeMode,
  maskAmounts,
  onChangeMaskAmounts,
  health,
  onOpenMaskPreview,
}) {
  const ollama = health?.diagnostics?.ollama;
  const routerai = health?.diagnostics?.routerai;
  const gpu = health?.diagnostics?.gpu;

  return (
    <ModalShell title="Контур безопасности и диагностика" onClose={onClose}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {MODES.map((m) => {
          const Icon = m.icon;
          const active = mode === m.id;
          return (
            <button
              key={m.id}
              className={`list-card-btn ${active ? 'selected' : ''}`}
              onClick={() => onChangeMode(m.id)}
            >
              <div style={{ display: 'flex', gap: 10 }}>
                <Icon size={17} color={active ? 'var(--accent)' : 'var(--text-secondary)'} style={{ marginTop: 2, flexShrink: 0 }} />
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14 }}>{m.title}</div>
                  <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 3 }}>
                    {m.desc}
                  </div>
                </div>
              </div>
              {active && <Check size={16} color="var(--accent)" style={{ flexShrink: 0 }} />}
            </button>
          );
        })}
      </div>

      <label
        className="list-card"
        style={{ cursor: 'pointer', justifyContent: 'flex-start', gap: 10 }}
      >
        <input
          type="checkbox"
          checked={maskAmounts}
          onChange={(e) => onChangeMaskAmounts(e.target.checked)}
        />
        <span style={{ fontSize: 13 }}>Маскировать денежные суммы (руб / ₽ / USD) при отправке в облако</span>
      </label>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 8 }}>
        <div className="list-card" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-secondary)' }}>
            <Cpu size={14} /> Локальный Ollama
          </div>
          <div style={{ fontWeight: 600, fontSize: 13 }}>
            {ollama?.ok ? ollama.target_model : 'Не подключён'}
          </div>
        </div>
        <div className="list-card" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-secondary)' }}>
            <Cloud size={14} /> RouterAI РФ
          </div>
          <div style={{ fontWeight: 600, fontSize: 13 }}>
            {routerai?.ok ? 'Ключ активен' : 'Нет ключа в .env'}
          </div>
        </div>
        {gpu?.info && (
          <div className="list-card" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
            <div style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>Видеокарта</div>
            <div style={{ fontWeight: 600, fontSize: 13 }}>{gpu.info.split(',')[0]}</div>
          </div>
        )}
      </div>

      <button
        className="tool-pill-btn"
        style={{ alignSelf: 'flex-start' }}
        onClick={() => {
          onClose();
          onOpenMaskPreview();
        }}
      >
        Предпросмотр обезличивания текущего текста и файлов
      </button>
    </ModalShell>
  );
}

export function ExamplesModal({ onClose, onPickExample }) {
  return (
    <ModalShell title="Примеры бизнес-задач" onClose={onClose}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {TASK_EXAMPLES.map((ex, i) => (
          <button
            key={i}
            className="list-card-btn"
            onClick={() => {
              onPickExample(ex);
              onClose();
            }}
          >
            <div>
              <div style={{ fontWeight: 600, fontSize: 14 }}>{ex.title}</div>
              <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 3 }}>
                {ex.desc}
              </div>
            </div>
          </button>
        ))}
      </div>
    </ModalShell>
  );
}

export function MaskPreviewModal({ maskPreview, onClose }) {
  if (!maskPreview) return null;
  return (
    <ModalShell title="Предпросмотр обезличивания (152-ФЗ)" onClose={onClose}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <span style={{ color: 'var(--text-secondary)' }}>Уровень риска:</span>
        <span className={`risk-badge ${maskPreview.scan.level}`}>
          {maskPreview.scan.level.toUpperCase()}
        </span>
        <span style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
          {maskPreview.scan.reasons.join(' · ')}
        </span>
      </div>

      <div>
        <div style={{ fontWeight: 600, marginBottom: 8 }}>
          Заменено сущностей: {maskPreview.replacements.length}
        </div>
        {maskPreview.replacements.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {maskPreview.replacements.map((r, idx) => (
              <span key={idx} className="attach-chip">
                {r.token} ← {r.original}
              </span>
            ))}
          </div>
        )}
      </div>

      <div>
        <div style={{ fontWeight: 600, marginBottom: 6 }}>Обезличенный текст для облака:</div>
        <pre className="preview-pre">{maskPreview.masked_text || '(пусто)'}</pre>
      </div>
    </ModalShell>
  );
}
