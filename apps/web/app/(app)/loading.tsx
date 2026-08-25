/** What fills the frame while a page is being fetched.
 *
 * Every page under this layout is force-dynamic, so a navigation cannot paint
 * until the server has finished querying. Without this the browser simply held
 * the previous page on screen -- nothing moved, and clicking Volať felt like
 * the click had been dropped. The rail and the org are already drawn by the
 * layout, so this only has to fill the work area, and the one honest thing to
 * say there is that something is on its way.
 */
export default function Loading() {
  return (
    <div className="flex h-full items-center justify-center">
      <span className="sr-only">Načítava sa…</span>
      <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-muted" aria-hidden />
    </div>
  );
}
