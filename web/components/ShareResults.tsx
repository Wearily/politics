"use client";

import { useEffect, useRef, useState } from "react";
import { at } from "../lib/base";
import { MOST_SHARED, firstPicks, shareText, shareable, wrap } from "../lib/results";
import type { TopicView } from "../lib/results";

// A picture and a text version of the person's own answers, on the topics
// they choose. Both are made in the browser; nothing is sent anywhere.

const WIDE = 1080, TALL = 1350, EDGE = 84;

function draw(canvas: HTMLCanvasElement, views: TopicView[], site: string) {
  const style = getComputedStyle(document.documentElement);
  const color = (name: string) => style.getPropertyValue(`--${name}`).trim();
  const serif = color("serif"), sans = color("sans");
  const pen = canvas.getContext("2d");
  if (!pen) return;
  pen.fillStyle = color("paper");
  pen.fillRect(0, 0, WIDE, TALL);
  pen.textBaseline = "alphabetic";
  pen.fillStyle = color("ink");
  pen.font = `500 76px ${serif}`;
  pen.fillText("Where I stand", EDGE, 150);
  pen.fillRect(EDGE, 188, WIDE - 2 * EDGE, 4);

  const top = 192, room = TALL - 120 - top;
  const slot = Math.min(room / Math.max(views.length, 1), 240);
  views.forEach((view, index) => {
    const y = top + index * slot;
    pen.font = `600 26px ${sans}`;
    pen.fillStyle = color("soft");
    pen.fillText(view.name, EDGE, y + 50);
    pen.font = `500 38px ${serif}`;
    pen.fillStyle = color("ink");
    wrap(view.text ?? "", WIDE - 2 * EDGE, (line) => pen.measureText(line).width)
      .forEach((line, row) => pen.fillText(line, EDGE, y + 98 + row * 46));
    if (index < views.length - 1) { pen.fillStyle = color("line"); pen.fillRect(EDGE, y + slot, WIDE - 2 * EDGE, 2); }
  });

  pen.font = `400 26px ${sans}`;
  pen.fillStyle = color("soft");
  pen.fillText(`Where do you stand? ${site}`, EDGE, TALL - 56);
}

export function ShareResults({ views, important }: { views: TopicView[]; important: string[] }) {
  const choices = shareable(views);
  const [picked, setPicked] = useState(() => firstPicks(views, important));
  const [said, setSaid] = useState("");
  const [canShare, setCanShare] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const shown = choices.filter((view) => picked.includes(view.id));
  const names = shown.map((view) => view.id).join();
  const link = () => `${window.location.origin}${at("/quiz/")}`;

  useEffect(() => {
    const probe = new File([""], "p.png", { type: "image/png" });
    setCanShare(typeof navigator.canShare === "function" && navigator.canShare({ files: [probe] }));
  }, []);
  useEffect(() => {
    if (canvas.current) draw(canvas.current, shown, link().replace(/^https?:\/\//, "").replace(/\/$/, ""));
  }, [names]);

  const picture = () => new Promise<File>((done, fail) => canvas.current!.toBlob(
    (blob) => (blob ? done(new File([blob], "where-i-stand.png", { type: "image/png" })) : fail(new Error("no picture"))), "image/png"));

  const share = async () => {
    try {
      await navigator.share({ files: [await picture()] });
    } catch (error) {
      if ((error as Error).name !== "AbortError") setSaid("Sharing did not work here. Save the picture instead.");
    }
  };
  const keep = async () => {
    try {
      const url = URL.createObjectURL(await picture());
      const anchor = Object.assign(document.createElement("a"), { href: url, download: "where-i-stand.png" });
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
      setSaid("Picture saved.");
    } catch { setSaid("The picture could not be made in this browser."); }
  };
  const copy = async () => {
    try { await navigator.clipboard.writeText(shareText(shown, link())); setSaid("Text copied."); }
    catch { setSaid("This browser did not allow copying."); }
  };

  if (!choices.length) return <section className="notice" id="share"><p>You did not pick a side on any broad question, so there is nothing to put on a summary yet.</p></section>;
  return (
    <section className="share" id="share" aria-label="Share your results">
      <canvas ref={canvas} width={WIDE} height={TALL} role="img" aria-label={`Summary picture. ${shown.map((view) => `${view.name}: ${view.text}`).join(" ")}`} />
      <div>
        <h2>Choose what to show</h2>
        <p className="soft small">Up to {MOST_SHARED} topics. The picture is made on your device and goes nowhere unless you share it.</p>
        <div className="chips">
          {choices.map((view) => {
            const on = picked.includes(view.id);
            return (
              <button key={view.id} aria-pressed={on} disabled={!on && shown.length >= MOST_SHARED}
                onClick={() => { setSaid(""); setPicked(on ? picked.filter((id) => id !== view.id) : [...picked, view.id]); }}>{view.name}</button>
            );
          })}
        </div>
        <div className="sharebuttons">
          {canShare && <button className="primary" disabled={!shown.length} onClick={share}>Share picture</button>}
          <button className={canShare ? "secondary" : "primary"} disabled={!shown.length} onClick={keep}>Save picture</button>
          <button className="secondary" disabled={!shown.length} onClick={copy}>Copy as text</button>
        </div>
        <p className="small" role="status">{said}</p>
      </div>
    </section>
  );
}
