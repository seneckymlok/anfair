"use client";

/** Two tabs, one destination: managing what the search side of Anfair found.
 *
 * Leady is the everyday view. Stráže sits next to it rather than in its own
 * nav slot because a recurring watch is not something a person opens daily —
 * it is set up once and checked on rarely, and the leads it produces surface
 * in the same book anyway. It used to live at the bottom of Prieskum, under a
 * page whose job is starting a single search; a watch is closer kin to what
 * this page manages than to what that one does.
 */

import { useState } from "react";
import { Library, type LibraryLead } from "@/components/library/Library";
import { type Folder } from "@/components/library/LibraryRail";
import { WatchPanel, type WatchCard } from "@/components/WatchPanel";

export function LibraryTabs({
  leads,
  folders,
  folderMembership,
  currentUserId,
  watches,
}: {
  leads: LibraryLead[];
  folders: Folder[];
  folderMembership: Record<string, string[]>;
  currentUserId: string;
  watches: WatchCard[];
}) {
  const [tab, setTab] = useState<"leads" | "watches">("leads");

  return (
    <div className="flex h-full flex-col">
      <div className="flex shrink-0 items-center gap-1 border-b border-edge px-4 pt-3">
        <TabButton active={tab === "leads"} onClick={() => setTab("leads")}>
          Leady
        </TabButton>
        <TabButton active={tab === "watches"} onClick={() => setTab("watches")}>
          Stráže
          {watches.length > 0 && (
            <span className="ml-1.5 text-faint">{watches.length}</span>
          )}
        </TabButton>
      </div>

      <div className="min-h-0 flex-1">
        {tab === "leads" ? (
          <Library
            leads={leads}
            folders={folders}
            folderMembership={folderMembership}
            currentUserId={currentUserId}
          />
        ) : (
          <div className="scroll-y h-full px-6 py-8">
            <div className="mx-auto max-w-2xl">
              <WatchPanel watches={watches} />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className={`t -mb-px border-b-2 px-3 py-2.5 text-[13.5px] font-medium ${
        active
          ? "border-lime text-ink"
          : "border-transparent text-faint hover:text-muted"
      }`}
    >
      {children}
    </button>
  );
}
