import { createHash } from "node:crypto";      // build time only

const COMMONS = "https://commons.wikimedia.org/wiki/Special:FilePath/";

// Where a small copy of a photo can be read by a script, for drawing it as a
// tab icon. Wikimedia's redirect pages do not allow that but its file server
// does, and files sit there under the start of their name's MD5.
export function iconFile(photo: string | null): string | null {
  if (!photo) return null;
  if (!photo.startsWith(COMMONS)) return photo.replace(/^http:/, "https:");
  const spaced = decodeURIComponent(photo.slice(COMMONS.length).split("?")[0]).replace(/ /g, "_");
  const file = spaced.charAt(0).toUpperCase() + spaced.slice(1);
  const hash = createHash("md5").update(file).digest("hex");
  const name = encodeURIComponent(file);
  const small = /\.(svg|tiff?)$/i.exec(file);
  return `https://upload.wikimedia.org/wikipedia/commons/thumb/${hash[0]}/${hash.slice(0, 2)}/${name}/120px-${name}${small ? (small[1].toLowerCase() === "svg" ? ".png" : ".jpg") : ""}`;
}
