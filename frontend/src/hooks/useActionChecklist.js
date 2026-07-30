const STORAGE_KEY = "smart-rental-completed-actions";

export function actionKey(action) {
  return `${action.action_type}|${action.equipment_code || ""}|${action.site_code || ""}|${action.title}`;
}

export function loadCompletedActions() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? new Set(JSON.parse(raw)) : new Set();
  } catch {
    return new Set();
  }
}

export function saveCompletedActions(completed) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...completed]));
}
