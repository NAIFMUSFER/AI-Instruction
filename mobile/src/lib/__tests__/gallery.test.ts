import assert from 'node:assert/strict';
import { test } from 'node:test';

import { findGalleryItem, GALLERY, isViewerUrl, PRIVACY_URL, viewerUrl } from '../gallery';

test('the gallery lists the one thing that can be opened today', () => {
  assert.equal(GALLERY.length, 1);
  assert.equal(GALLERY[0].title, 'عمارة سكنية ٢٠×٢٥');
  assert.equal(GALLERY[0].id, 'apartment-20x25');
});

test('the viewer address is the live viewer opened as a guest on the example', () => {
  assert.equal(
    viewerUrl(GALLERY[0].id),
    'https://sprightly-selkie-d906c3.netlify.app/?guest=1&example=apartment-20x25'
  );
  assert.equal(
    viewerUrl('a b&c'),
    'https://sprightly-selkie-d906c3.netlify.app/?guest=1&example=a%20b%26c'
  );
});

test('only ids in the gallery are found', () => {
  assert.equal(findGalleryItem('apartment-20x25')?.title, 'عمارة سكنية ٢٠×٢٥');
  assert.equal(findGalleryItem('villa'), null);
  assert.equal(findGalleryItem(undefined), null);
  assert.equal(findGalleryItem(['apartment-20x25']), null);
});

test('isViewerUrl keeps the web view on the viewer and sends other links away', () => {
  assert.equal(isViewerUrl(viewerUrl('apartment-20x25')), true);
  assert.equal(isViewerUrl('https://sprightly-selkie-d906c3.netlify.app'), true);
  assert.equal(isViewerUrl('https://sprightly-selkie-d906c3.netlify.app/app/index.js'), true);
  assert.equal(isViewerUrl(PRIVACY_URL), true);
  assert.equal(isViewerUrl('about:blank'), true);
  assert.equal(isViewerUrl('https://sprightly-selkie-d906c3.netlify.app.evil.example/'), false);
  assert.equal(isViewerUrl('https://example.com/?next=https://sprightly-selkie-d906c3.netlify.app/'), false);
  assert.equal(isViewerUrl('http://sprightly-selkie-d906c3.netlify.app/'), false);
  assert.equal(isViewerUrl('javascript:alert(1)'), false);
});
