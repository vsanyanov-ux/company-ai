import {
  Blocks,
  ChevronDown,
  ChevronsLeft,
  FolderOpen,
  Lightbulb,
  Shield,
  ShieldCheck,
  SquarePen,
  Trash2,
} from 'lucide-react';

export default function Sidebar({
  collapsed,
  onToggleCollapse,
  workspaceTab,
  onChangeWorkspaceTab,
  onNewChat,
  onOpenModal,
  filesCount,
  skillsCount,
  chats,
  activeChatId,
  onSelectChat,
  onDeleteChat,
  mode,
  health,
}) {
  const ollamaOk = health?.diagnostics?.ollama?.ok;
  const routerOk = health?.diagnostics?.routerai?.ok;

  const modeTitle =
    mode === 'local'
      ? 'Локально (Ollama GPU)'
      : mode === 'cloud_masked'
      ? 'Облако РФ (152-ФЗ)'
      : 'Авто-светофор';

  const dotClass =
    mode === 'local'
      ? ollamaOk
        ? 'green'
        : 'red'
      : mode === 'cloud_masked'
      ? routerOk
        ? 'yellow'
        : 'red'
      : ollamaOk || routerOk
      ? 'green'
      : 'yellow';

  return (
    <aside className={`sidebar ${collapsed ? 'collapsed' : ''}`}>
      <div className="sidebar-header">
        <div className="brand-lockup">
          <div className="brand-icon">
            <Shield size={15} />
          </div>
          <span className="brand-name">Company AI</span>
          <span className="brand-tag">для бизнеса</span>
        </div>
        <button
          className="icon-btn"
          onClick={onToggleCollapse}
          title="Свернуть панель"
          aria-label="Свернуть панель"
        >
          <ChevronsLeft size={18} />
        </button>
      </div>

      <div className="mode-tabs" role="tablist" aria-label="Режим работы">
        <button
          role="tab"
          aria-selected={workspaceTab === 'chat'}
          className={`mode-tab ${workspaceTab === 'chat' ? 'active' : ''}`}
          onClick={() => onChangeWorkspaceTab('chat')}
        >
          Чат
        </button>
        <button
          role="tab"
          aria-selected={workspaceTab === 'tasks'}
          className={`mode-tab ${workspaceTab === 'tasks' ? 'active' : ''}`}
          onClick={() => onChangeWorkspaceTab('tasks')}
        >
          Задачи
        </button>
      </div>

      <nav className="sidebar-nav" aria-label="Основная навигация">
        <button className="nav-item" onClick={onNewChat}>
          <span className="nav-item-left">
            <SquarePen size={16} />
            <span>{workspaceTab === 'tasks' ? 'Новая задача' : 'Новый чат'}</span>
          </span>
        </button>

        <button className="nav-item" onClick={() => onOpenModal('skills')}>
          <span className="nav-item-left">
            <Blocks size={16} />
            <span>Скилы и навыки</span>
          </span>
          {skillsCount > 0 && <span className="nav-count">{skillsCount}</span>}
        </button>

        <button className="nav-item" onClick={() => onOpenModal('security')}>
          <span className="nav-item-left">
            <ShieldCheck size={16} />
            <span>Контур и защита</span>
          </span>
        </button>

        <button className="nav-item" onClick={() => onOpenModal('knowledge')}>
          <span className="nav-item-left">
            <FolderOpen size={16} />
            <span>Базы знаний</span>
          </span>
          {filesCount > 0 && <span className="nav-count">{filesCount}</span>}
        </button>

        <button className="nav-item" onClick={() => onOpenModal('examples')}>
          <span className="nav-item-left">
            <Lightbulb size={16} />
            <span>Примеры задач</span>
          </span>
        </button>
      </nav>

      <div className="recent-section">
        <div className="recent-label">Недавние</div>
        <div className="recent-list">
          {chats.length === 0 ? (
            <div style={{ padding: '6px 10px', fontSize: 12.5, color: 'var(--text-muted)' }}>
              История пока пуста
            </div>
          ) : (
            chats.map((c) => (
              <div
                key={c.id}
                className={`recent-item ${c.id === activeChatId ? 'active' : ''}`}
                onClick={() => onSelectChat(c.id)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') onSelectChat(c.id);
                }}
              >
                <span className="recent-title">{c.title}</span>
                <button
                  className="recent-delete"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteChat(c.id);
                  }}
                  title="Удалить из истории"
                  aria-label="Удалить из истории"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))
          )}
        </div>
      </div>

      <div className="sidebar-footer">
        <button className="workspace-btn" onClick={() => onOpenModal('security')}>
          <div className="workspace-avatar">AI</div>
          <div className="workspace-info">
            <div className="workspace-name">{modeTitle}</div>
            <div className="workspace-sub">
              <span className={`dot ${dotClass}`} />
              <span>
                {ollamaOk ? 'Ollama готов' : 'Ollama не в сети'}
                {routerOk ? ' · РФ облако' : ''}
              </span>
            </div>
          </div>
          <ChevronDown size={15} color="var(--text-muted)" />
        </button>
      </div>
    </aside>
  );
}
