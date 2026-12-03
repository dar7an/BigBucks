import {afterEach, describe, expect, test, vi} from 'vitest';
import {installReducedMotionWorkaround} from '../reduced-motion';

describe('installReducedMotionWorkaround', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    document.body.innerHTML = '';
  });

  test('removes spatial keyframes only from ui-sdk sheet-presented popup animations', () => {
    const sheet = document.createElement('div');
    sheet.setAttribute('data-slot', 'combobox-content');
    sheet.setAttribute('data-presentation', 'sheet');
    const desktopPopup = document.createElement('div');
    desktopPopup.setAttribute('data-slot', 'combobox-content');
    const ordinary = document.createElement('div');
    document.body.append(sheet, desktopPopup, ordinary);

    const original = vi.fn(function animate(this: Element, _keyframes: Keyframe[] | PropertyIndexedKeyframes | null, _options?: number | KeyframeAnimationOptions) {
      return {target: this} as unknown as Animation;
    });
    Object.defineProperty(Element.prototype, 'animate', {configurable: true, writable: true, value: original});
    vi.stubGlobal('matchMedia', vi.fn(() => ({
      matches: true,
      media: '(prefers-reduced-motion: reduce)',
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })) as unknown as typeof matchMedia);

    installReducedMotionWorkaround();

    sheet.animate([
      {translate: '0px 417px', opacity: 0, '--drawer-dim': '0'} as Keyframe,
      {translate: '0px', opacity: 1, '--drawer-dim': '1'} as Keyframe,
    ], {duration: 500, delay: 30, endDelay: 20});
    desktopPopup.animate([{translate: '0px 417px'}, {translate: '0px'}], {duration: 500});
    ordinary.animate([{translate: '0px 417px'}, {translate: '0px'}], {duration: 500});

    expect(original.mock.calls[0][0]).toEqual([
      {translate: '0px', opacity: 0, '--drawer-dim': '0'},
      {translate: '0px', opacity: 1, '--drawer-dim': '1'},
    ]);
    expect(original.mock.calls[0][1]).toMatchObject({duration: 120, delay: 0, endDelay: 0});
    expect(original.mock.calls[1][0]).toEqual([{translate: '0px 417px'}, {translate: '0px'}]);
    expect(original.mock.calls[1][1]).toMatchObject({duration: 500});
    expect(original.mock.calls[2][0]).toEqual([{translate: '0px 417px'}, {translate: '0px'}]);
    expect(original.mock.calls[2][1]).toMatchObject({duration: 500});
  });
});
