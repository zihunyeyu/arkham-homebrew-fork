import { defineComponent, h } from 'vue';

function createIcon(name: string, children: () => ReturnType<typeof h>[]) {
  return defineComponent({
    name,
    render() {
      return h(
        'svg',
        {
          xmlns: 'http://www.w3.org/2000/svg',
          viewBox: '0 0 256 256',
          fill: 'currentColor',
          'aria-hidden': 'true',
        },
        children()
      );
    },
  });
}

// Archive / package export icon (pure path + circle, zero clipPath, theme-adaptive)
export const StandardExportIcon = createIcon('StandardExportIcon', () => [
  h('path', {
    d: 'M48 80H208V200A16 16 0 0 1 192 216H64A16 16 0 0 1 48 200Z',
    'fill-opacity': '0.18',
  }),
  h('path', {
    d: 'M224 64V88A16 16 0 0 1 208 104V200A24 24 0 0 1 184 224H72A24 24 0 0 1 48 200V104A16 16 0 0 1 32 88V64A24 24 0 0 1 56 40H200A24 24 0 0 1 224 64ZM56 56A8 8 0 0 0 48 64V88H208V64A8 8 0 0 0 200 56ZM192 104H64V200A8 8 0 0 0 72 208H184A8 8 0 0 0 192 200Z',
  }),
  h('path', {
    d: 'M128 118A8 8 0 0 1 136 126V168.69L150.34 154.34A8 8 0 0 1 161.66 165.66L133.66 193.66A8 8 0 0 1 122.34 193.66L94.34 165.66A8 8 0 0 1 105.66 154.34L120 168.69V126A8 8 0 0 1 128 118Z',
  }),
]);

// Multi-target push gateway icon
export const PushGatewayIcon = createIcon('PushGatewayIcon', () => [
  h('circle', { cx: '64', cy: '128', r: '28', 'fill-opacity': '0.2' }),
  h('circle', { cx: '196', cy: '64', r: '22', 'fill-opacity': '0.2' }),
  h('circle', { cx: '196', cy: '192', r: '22', 'fill-opacity': '0.2' }),
  h('path', {
    d: 'M196 34A30 30 0 0 0 168.21 75.08L91.57 113.4A36 36 0 1 0 91.57 142.6L168.21 180.92A30 30 0 1 0 175.37 166.6L96 126.92L175.37 89.4A30 30 0 1 0 196 34ZM64 148A20 20 0 1 1 84 128A20 20 0 0 1 64 148ZM196 78A14 14 0 1 1 210 64A14 14 0 0 1 196 78ZM196 206A14 14 0 1 1 210 192A14 14 0 0 1 196 206Z',
  }),
]);

// Target profile config / sliders icon
export const ProfileManageIcon = createIcon('ProfileManageIcon', () => [
  h('circle', { cx: '96', cy: '80', r: '20', 'fill-opacity': '0.22' }),
  h('circle', { cx: '168', cy: '176', r: '20', 'fill-opacity': '0.22' }),
  h('path', {
    d: 'M40 88H68.84A28 28 0 0 0 123.16 88H216A8 8 0 0 0 216 72H123.16A28 28 0 0 0 68.84 72H40A8 8 0 0 0 40 88ZM96 68A12 12 0 1 1 84 80A12 12 0 0 1 96 68ZM216 168H195.16A28 28 0 0 0 140.84 168H40A8 8 0 0 0 40 184H140.84A28 28 0 0 0 195.16 184H216A8 8 0 0 0 216 168ZM168 188A12 12 0 1 1 180 176A12 12 0 0 1 168 188Z',
  }),
]);

// Ping / connectivity pulse icon
export const PingPulseIcon = createIcon('PingPulseIcon', () => [
  h('circle', { cx: '128', cy: '128', r: '88', 'fill-opacity': '0.14' }),
  h('path', {
    d: 'M24 136H68.26L92.42 84.59A8 8 0 0 1 107.07 84.9L144.69 175.18L168.42 124.59A8 8 0 0 1 175.66 120H232A8 8 0 0 1 232 136H180.74L151.58 198.17A8 8 0 0 1 136.93 197.86L99.31 107.58L79.58 149.41A8 8 0 0 1 72.34 154H24A8 8 0 0 1 24 136Z',
  }),
]);

// Retry loop icon
export const RetryLoopIcon = createIcon('RetryLoopIcon', () => [
  h('circle', { cx: '128', cy: '128', r: '72', 'fill-opacity': '0.12' }),
  h('path', {
    d: 'M208 48V96A8 8 0 0 1 200 104H152A8 8 0 0 1 152 88H181.65A72 72 0 1 0 197.57 146.53A8 8 0 1 1 213.09 150.59A88 88 0 1 1 192 75.5V48A8 8 0 0 1 208 48Z',
  }),
]);
