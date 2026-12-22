import type { ComponentProps } from "react";
import { page } from "../lib/base";

// A link inside the site: an ordinary one. Every page is a small finished
// file, so the browser's own loading is quick, and nothing is fetched for the
// pages behind links nobody follows. (next/link fetches those as they come on
// screen, and a map alone has fifty.)
export default function Go({ href, ...rest }: ComponentProps<"a"> & { href: string }) {
  return <a {...rest} href={page(href)} />;
}
