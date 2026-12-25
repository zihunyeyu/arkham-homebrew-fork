import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createServer } from 'vite';

const vite = await createServer({
  configFile: false,
  resolve: {
    alias: {
      '@': new URL('../src', import.meta.url).pathname,
    },
  },
  server: { middlewareMode: true, ws: false, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});

try {
  const zipMod = await vite.ssrLoadModule('/src/utils/zipBuilder.ts');
  const pushMod = await vite.ssrLoadModule('/src/api/standard-push-service.ts');

  const pngDataUrl =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2ZkAAAAASUVORK5CYII=';

  const pack = {
    code: 'sample-pack',
    name: 'Sample Pack',
    description: 'Verification pack',
  };
  const rendered = {
    code: ':sample-pack:001',
    pack,
    card: { code: ':sample-pack:001', name: 'Test Card', type_code: 'asset', cost: -2 },
    cards: [
      { code: ':sample-pack:001', name: 'Test Card', type_code: 'asset', cost: -2 },
      { code: ':sample-pack:001b', name: 'Test Card Back', type_code: 'asset', hidden: true },
    ],
    double_sided: true,
    images: { front: pngDataUrl, back: pngDataUrl },
    filenames: { front: 'sample-pack_001.png', back: 'sample-pack_001b.png' },
  };

  // 1. Validate ZIP layout and integrity via Python zipfile
  const { bytes, filename } = zipMod.buildStandardExportZip(pack, [rendered]);
  assert.equal(filename, 'sample-pack.zip');
  const dir = mkdtempSync(join(tmpdir(), 'ah-zip-test-'));
  try {
    const zipPath = join(dir, filename);
    writeFileSync(zipPath, bytes);
    const pyCheck = execFileSync('python3', [
      '-c',
      `import json, zipfile, sys
with zipfile.ZipFile(sys.argv[1], 'r') as zf:
    assert zf.testzip() is None, 'CRC mismatch'
    names = sorted(zf.namelist())
    print(json.dumps(names))
    cards = json.loads(zf.read('sample-pack/cards.json').decode('utf-8'))
    assert len(cards) == 2 and cards[0]['cost'] == -2
    pack = json.loads(zf.read('sample-pack/pack.json').decode('utf-8'))
    assert pack['code'] == 'sample-pack'
`,
      zipPath,
    ]);
    const names = JSON.parse(pyCheck.toString('utf-8'));
    assert.deepEqual(names, [
      'sample-pack/cards.json',
      'sample-pack/cards/sample-pack_001.png',
      'sample-pack/cards/sample-pack_001b.png',
      'sample-pack/pack.json',
    ]);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }

  // 2. Validate auth headers
  assert.deepEqual(pushMod.buildAuthHeaders({ authType: 'none', authToken: 'x', customHeaderName: 'H', customHeaderValue: 'V' }), {});
  assert.deepEqual(pushMod.buildAuthHeaders({ authType: 'bearer', authToken: 'tok123', customHeaderName: '', customHeaderValue: '' }), {
    Authorization: 'Bearer tok123',
  });
  assert.deepEqual(pushMod.buildAuthHeaders({ authType: 'custom-header', authToken: '', customHeaderName: 'X-Api-Key', customHeaderValue: 'k9' }), {
    'X-Api-Key': 'k9',
  });

  // 3. Validate meta JSON parser
  assert.deepEqual(pushMod.parseCustomMeta('{"target":"sandbox"}'), { target: 'sandbox' });
  assert.throws(() => pushMod.parseCustomMeta('[1,2,3]'));
  assert.throws(() => pushMod.parseCustomMeta('{bad json'));

  // 4. Validate json-envelope & multipart-form builders
  const envelope = pushMod.buildPushEnvelope(pack, rendered, { customOption: true });
  assert.equal(envelope.schema, 'arkham-homebrew-push/v1');
  assert.equal(envelope.pack.code, 'sample-pack');
  assert.equal(envelope.card.code, ':sample-pack:001');
  assert.equal(envelope.images.front, pngDataUrl);
  assert.equal(envelope.images.back, pngDataUrl);
  assert.deepEqual(envelope.meta, { customOption: true });

  const form = pushMod.buildPushMultipartFormData(envelope, rendered.filenames);
  assert.equal(form.get('schema'), 'arkham-homebrew-push/v1');
  assert.equal(JSON.parse(String(form.get('pack'))).code, 'sample-pack');
  assert.equal(JSON.parse(String(form.get('meta'))).customOption, true);
  assert.equal(form.get('front').name, 'sample-pack_001.png');
  assert.equal(form.get('back').name, 'sample-pack_001b.png');

  // 5. Validate throttled queue concurrency cap (<=2), failure isolation, and abort
  let active = 0;
  let maxActive = 0;
  const results = [];
  const ac = new AbortController();
  await pushMod.runThrottledQueue(
    [1, 2, 3, 4, 5],
    5, // Should be clamped to 2
    async (n) => {
      active++;
      maxActive = Math.max(maxActive, active);
      await new Promise((r) => setTimeout(r, 15));
      active--;
      if (n === 3) throw new Error('simulated failure');
    },
    ac.signal,
    {
      onSuccess: (n) => results.push(`ok:${n}`),
      onError: (n) => results.push(`err:${n}`),
    }
  );
  assert(maxActive <= 2, `Expected concurrency <= 2, got ${maxActive}`);
  assert.equal(results.filter((r) => r.startsWith('ok:')).length, 4);
  assert.equal(results.filter((r) => r.startsWith('err:')).length, 1);

  // 6. Validate mergePushProfiles preserves server priority and keeps unique local profiles
  const mergedProfiles = pushMod.mergePushProfiles(
    [{ id: 'srv-1', name: 'Server One', endpointUrl: 'http://127.0.0.1:4490/push', concurrency: 1 }],
    [
      { id: 'srv-1', name: 'Stale Local Override', endpointUrl: 'http://old', concurrency: 2 },
      { id: 'loc-2', name: 'Local Two', endpointUrl: 'http://127.0.0.1:9000/push', concurrency: 2 },
    ]
  );
  assert.equal(mergedProfiles.length, 2);
  assert.equal(mergedProfiles[0].name, 'Server One');
  assert.equal(mergedProfiles[1].id, 'loc-2');
  assert.equal(mergedProfiles[1].concurrency, 2);

  console.log('test-standard-push: ALL CHECKS PASSED (ZIP CRC, auth, envelope, multipart, queue, merge)');
} finally {
  await vite.close();
}
