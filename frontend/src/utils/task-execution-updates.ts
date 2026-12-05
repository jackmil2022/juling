const listeners = new Set<(taskIds?: ReadonlySet<string>) => void>();

export function subscribeToTaskExecution(listener: (taskIds?: ReadonlySet<string>) => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function notifyTaskExecution(taskIds?: ReadonlySet<string>) {
  for (const listener of listeners) listener(taskIds);
}
