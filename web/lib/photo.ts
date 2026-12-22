// Which file to ask for when a photo is shown at a given size.
//
// Wikimedia makes thumbnails in a few fixed widths and rounds any other up
// to the next, so asking for 160 downloads 250. We ask for the smallest that
// is sharp: one for ordinary screens, one for phones and other dense ones.
// A legislature's own site keeps one file per portrait, so that is used as is.
const WIDTHS = [60, 120, 250, 330, 500];
const COMMONS = "https://commons.wikimedia.org/wiki/Special:FilePath/";
const BLUR = 1.07;      // a file may be this much narrower than the space: nobody can see it at these sizes

const width = (pixels: number) => WIDTHS.find((one) => one * BLUR >= pixels) ?? WIDTHS[WIDTHS.length - 1];

export function photoFiles(photo: string, size: number): { src: string; srcSet?: string } {
  if (!photo.startsWith(COMMONS)) return { src: photo.replace(/^http:/, "https:") };
  // The address Special:FilePath itself sends people on to: one stop fewer for every photo.
  const file = photo.slice(COMMONS.length).split("?")[0].replace(/%20/g, "_");
  const at = (pixels: number) => `https://commons.wikimedia.org/w/index.php?title=Special:Redirect/file/${file}&width=${pixels}`;
  const [plain, dense] = [width(size), width(size * 2)];
  return { src: at(plain), srcSet: plain === dense ? undefined : `${at(plain)} 1x, ${at(dense)} 2x` };
}
