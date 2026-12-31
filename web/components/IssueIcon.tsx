import { at } from "../lib/base";
import { ICONS, LOCAL } from "../lib/icons";

// Every page draws from one file, so a page with ninety issues does not carry
// ninety drawings.
export function IssueIcon({ axis }: { axis: string }) {
  const name = axis.startsWith("race_") ? LOCAL : ICONS[axis];
  return name ? <svg className="icon" aria-hidden="true" width={18} height={18}><use href={at(`/icons.svg#${name}`)} /></svg> : null;
}
