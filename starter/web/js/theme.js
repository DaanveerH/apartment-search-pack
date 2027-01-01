// Runs before the first paint so the page never flashes the wrong theme.
{
  let saved = null;
  try { saved = localStorage.getItem("starter-theme"); } catch { /* private windows may refuse */ }
  document.documentElement.dataset.theme = saved || (matchMedia("(prefers-color-scheme: dark)").matches ? "dusk" : "day");
}
