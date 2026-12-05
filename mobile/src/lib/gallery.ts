/**
 * What the gallery can really open today, and the web viewer's address.
 *
 * To add a card, add an item to `GALLERY`: the gallery screen lists them and
 * the viewer screen only opens ids found here.
 */

/** The live product viewer. */
export const VIEWER_ORIGIN = 'https://sprightly-selkie-d906c3.netlify.app';

/** The product's privacy policy page. */
export const PRIVACY_URL = `${VIEWER_ORIGIN}/privacy.html`;

/** The product's website, where uploads and full projects live today. */
export const WEBSITE_URL = `${VIEWER_ORIGIN}/`;

export type GalleryItem = {
  /** Also the `example` value the viewer is opened with. */
  id: string;
  title: string;
  note: string;
};

export const GALLERY: readonly GalleryItem[] = [
  {
    id: 'apartment-20x25',
    title: 'عمارة سكنية ٢٠×٢٥',
    note: 'مثال جاهز، يفتح بدون حساب.',
  },
];

export function findGalleryItem(id: unknown): GalleryItem | null {
  if (typeof id !== 'string') return null;
  return GALLERY.find((item) => item.id === id) ?? null;
}

/** Address of the viewer for an example, opened as a guest. */
export function viewerUrl(example: string): string {
  return `${VIEWER_ORIGIN}/?guest=1&example=${encodeURIComponent(example)}`;
}

/**
 * Whether an address belongs to the viewer itself. The in-app web view stays
 * on these; any other link is handed to the system browser.
 */
export function isViewerUrl(url: string): boolean {
  if (url === 'about:blank' || url === 'about:srcdoc') return true;
  return url === VIEWER_ORIGIN || url.startsWith(`${VIEWER_ORIGIN}/`) || url.startsWith(`${VIEWER_ORIGIN}?`);
}
