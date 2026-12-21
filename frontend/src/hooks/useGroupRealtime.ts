import { useEffect, useRef, useState } from "react";

import { getSupabaseClient } from "../lib/supabase";

export type RealtimeStatus = "live" | "connecting" | "disabled";

export type RealtimeTable =
  | "coffee_coffeeoftheweek"
  | "coffee_brewround"
  | "coffee_cuptasting";

const REALTIME_TABLES: readonly RealtimeTable[] = [
  "coffee_coffeeoftheweek",
  "coffee_brewround",
  "coffee_cuptasting",
];

export interface RealtimeTicks {
  coffees: number;
  brews: number;
  tastings: number;
}

export function useGroupRealtime(groupId: string | null | undefined): {
  status: RealtimeStatus;
  ticks: RealtimeTicks;
} {
  const [status, setStatus] = useState<RealtimeStatus>("disabled");
  const [ticks, setTicks] = useState<RealtimeTicks>({
    coffees: 0,
    brews: 0,
    tastings: 0,
  });

  const pendingTablesRef = useRef<Set<RealtimeTable>>(new Set());
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!groupId) {
      setStatus("disabled");
      return;
    }

    const supabase = getSupabaseClient();
    if (!supabase) {
      setStatus("disabled");
      return;
    }

    setStatus("connecting");

    const scheduleFlush = (table: RealtimeTable) => {
      pendingTablesRef.current.add(table);
      if (timerRef.current !== null) return;
      timerRef.current = setTimeout(() => {
        const flushed = new Set(pendingTablesRef.current);
        pendingTablesRef.current.clear();
        timerRef.current = null;

        setTicks((prev) => ({
          coffees: prev.coffees + (flushed.has("coffee_coffeeoftheweek") ? 1 : 0),
          brews: prev.brews + (flushed.has("coffee_brewround") ? 1 : 0),
          tastings: prev.tastings + (flushed.has("coffee_cuptasting") ? 1 : 0),
        }));
      }, 250);
    };

    let channel = supabase.channel(`group:${groupId}`);

    for (const table of REALTIME_TABLES) {
      channel = channel
        .on(
          "postgres_changes",
          {
            event: "INSERT",
            schema: "public",
            table,
            filter: `group_id=eq.${groupId}`,
          },
          () => scheduleFlush(table),
        )
        .on(
          "postgres_changes",
          {
            event: "UPDATE",
            schema: "public",
            table,
            filter: `group_id=eq.${groupId}`,
          },
          () => scheduleFlush(table),
        )
        // Under RLS, Postgres DELETE events only expose the PK (`payload.old.id`),
        // so subscribe without the group_id filter as documented in README.md.
        .on(
          "postgres_changes",
          {
            event: "DELETE",
            schema: "public",
            table,
          },
          () => scheduleFlush(table),
        );
    }

    channel.subscribe((subStatus) => {
      if (subStatus === "SUBSCRIBED") {
        setStatus("live");
      } else if (subStatus === "CHANNEL_ERROR" || subStatus === "TIMED_OUT" || subStatus === "CLOSED") {
        setStatus("disabled");
      }
    });

    return () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      void supabase.removeChannel(channel);
    };
  }, [groupId]);

  return { status, ticks };
}
