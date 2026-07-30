import { useMemo, useState } from "react";
import { actionKey, loadCompletedActions, saveCompletedActions } from "../../hooks/useActionChecklist.js";

export default function ActionPanel({ actions }) {
  const [completed, setCompleted] = useState(() => loadCompletedActions());

  const sortedActions = useMemo(() => {
    return [...actions].sort((a, b) => {
      const aDone = completed.has(actionKey(a));
      const bDone = completed.has(actionKey(b));
      if (aDone === bDone) return a.priority - b.priority;
      return aDone ? 1 : -1;
    });
  }, [actions, completed]);

  const pendingCount = useMemo(
    () => actions.filter((action) => !completed.has(actionKey(action))).length,
    [actions, completed]
  );

  const toggleAction = (action) => {
    const key = actionKey(action);
    setCompleted((prev) => {
      const next = new Set(prev);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      saveCompletedActions(next);
      return next;
    });
  };

  const clearCompleted = () => {
    const next = new Set();
    setCompleted(next);
    saveCompletedActions(next);
  };

  return (
    <section className="card action-panel">
      <div className="action-panel-header">
        <div>
          <h2>What to do today</h2>
          {actions.length > 0 && (
            <p className="muted action-progress">
              {pendingCount} remaining · {actions.length - pendingCount} done
            </p>
          )}
        </div>
        {completed.size > 0 && (
          <button type="button" className="text-button" onClick={clearCompleted}>
            Reset checklist
          </button>
        )}
      </div>

      <div className="action-list">
        {actions.length === 0 && <p className="muted">Loading actions...</p>}
        {sortedActions.map((action, index) => {
          const key = actionKey(action);
          const isDone = completed.has(key);
          return (
            <label
              key={`${key}-${index}`}
              className={`action-item ${action.severity} ${isDone ? "completed" : ""}`}
            >
              <input
                type="checkbox"
                className="action-checkbox"
                checked={isDone}
                onChange={() => toggleAction(action)}
                aria-label={`Mark done: ${action.title}`}
              />
              <div className="action-content">
                <h4>{action.title}</h4>
                <p>{action.description}</p>
                {isDone && <span className="done-badge">Completed</span>}
              </div>
            </label>
          );
        })}
      </div>
    </section>
  );
}
