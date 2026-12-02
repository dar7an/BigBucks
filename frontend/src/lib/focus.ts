export function focusNamedField(name: string) {
  window.requestAnimationFrame(() => {
    const control = document.querySelector<HTMLElement>(`[name="${CSS.escape(name)}"]`);
    control?.focus();
  });
}
