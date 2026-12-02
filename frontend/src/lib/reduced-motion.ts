const uiSdkMotionPrefix = /^(menu|combobox|select|popover|dialog|alert-dialog|drawer|tooltip|hover-card)(-|$)/;
let installed = false;

function isUiSdkMotionTarget(element: Element) {
  const slot = element.getAttribute('data-slot');
  return Boolean(slot && uiSdkMotionPrefix.test(slot));
}

function finishUiSdkAnimations() {
  document.querySelectorAll('[data-slot]').forEach(element => {
    if (!isUiSdkMotionTarget(element)) return;
    element.getAnimations().forEach(animation => {
      if (animation.playState === 'running') animation.finish();
    });
  });
}

export function installReducedMotionWorkaround() {
  if (installed || typeof window === 'undefined' || typeof Element.prototype.animate !== 'function') return;
  installed = true;

  // ui-sdk drives sheet motion with WAAPI, which CSS reduced-motion rules cannot reach.
  // Shortening only ui-sdk popup animations preserves their finish events and lifecycle.
  const originalAnimate = Element.prototype.animate;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

  Element.prototype.animate = function animate(
    this: Element,
    keyframes: Keyframe[] | PropertyIndexedKeyframes | null,
    options?: number | KeyframeAnimationOptions,
  ) {
    let nextOptions = options;
    if (reducedMotion.matches && isUiSdkMotionTarget(this)) {
      nextOptions =
        typeof options === 'number'
          ? 1
          : {
              ...options,
              delay: 0,
              duration: 1,
              endDelay: 0,
              iterations: 1,
            };
    }
    return originalAnimate.call(this, keyframes, nextOptions);
  };

  reducedMotion.addEventListener('change', () => {
    if (reducedMotion.matches) finishUiSdkAnimations();
  });
}
