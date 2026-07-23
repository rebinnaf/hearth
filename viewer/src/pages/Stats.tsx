import { Box, Heading, HStack, SimpleGrid, Text } from "@chakra-ui/react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CategoryBars } from "../charts/CategoryBars";
import { Histogram } from "../charts/Histogram";
import { SpawnScatter, type SpawnPt } from "../charts/SpawnScatter";
import { StatTiles } from "../components/StatTiles";
import { c } from "../theme";
import type { Audit, DatasetEntry, Episode } from "../types";

const DEFAULT_DS = "lift-cup-demo-v2";

const selectStyle: React.CSSProperties = {
  background: c.panelHi,
  color: c.text,
  border: `1px solid ${c.border}`,
  borderRadius: 6,
  padding: "5px 8px",
  fontSize: 13,
};

export default function Stats() {
  const [params, setParams] = useSearchParams();
  const [datasets, setDatasets] = useState<DatasetEntry[]>([]);
  const [dsId, setDsId] = useState<string | null>(null);
  const [eps, setEps] = useState<Episode[] | null>(null);

  useEffect(() => {
    const fromUrl = params.get("d");
    fetch("/data/index.json")
      .then((r) => r.json())
      .then((d) => {
        const items: DatasetEntry[] = d.datasets ?? [];
        setDatasets(items);
        setDsId(
          items.find((x) => x.id === fromUrl)?.id ??
            items.find((x) => x.id === DEFAULT_DS)?.id ??
            items[0]?.id ??
            null
        );
      });
    // read the URL once on mount
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!dsId) return;
    setEps(null);
    fetch(`/data/${dsId}/episodes.json`)
      .then((r) => r.json())
      .then((m) => setEps(m.episodes));
  }, [dsId]);

  const audit: Audit | null = datasets.find((x) => x.id === dsId)?.audit ?? null;

  const d = useMemo(() => {
    if (!eps) return null;
    const num = (k: string) =>
      eps.map((e) => Number(e.params?.[k])).filter((v) => !Number.isNaN(v));
    const catCount = (get: (e: Episode) => unknown): [string, number][] => {
      const m = new Map<string, number>();
      for (const e of eps) {
        const v = get(e);
        if (typeof v === "string" && v) m.set(v, (m.get(v) ?? 0) + 1);
      }
      return [...m.entries()].sort((a, b) => b[1] - a[1]);
    };
    const spawn: SpawnPt[] = eps
      .filter((e) => Array.isArray(e.params?.cup_pos_xy))
      .map((e) => {
        const xy = e.params!.cup_pos_xy as number[];
        return { x: Number(xy[0]), y: Number(xy[1]), ok: e.success, ep: e.episode_index };
      });
    const light = eps
      .map((e) => (e.params?.light as Record<string, number> | undefined)?.color_temp_k)
      .filter((v): v is number => typeof v === "number");
    const labeled = eps.filter((e) => typeof e.success === "boolean");
    return {
      n: eps.length,
      okPct: labeled.length
        ? (100 * labeled.filter((e) => e.success).length) / labeled.length
        : null,
      meanLen: eps.reduce((s, e) => s + e.length_s, 0) / eps.length,
      scale: num("cup_scale"),
      mass: num("cup_mass_kg"),
      friction: num("cup_friction_static"),
      textures: catCount((e) =>
        typeof e.params?.table_texture === "string"
          ? (e.params.table_texture as string).replace(".jpg", "")
          : undefined
      ),
      hdris: catCount((e) =>
        typeof e.params?.hdri === "string"
          ? (e.params.hdri as string).replace(/_4k\.(hdr|exr)$/, "")
          : undefined
      ),
      failureModes: catCount((e) => e.failure_mode),
      outcomes: catCount((e) => e.outcome),
      strategies: catCount((e) => e.params?.strategy),
      tablecloth: catCount((e) =>
        typeof e.params?.tablecloth === "boolean"
          ? e.params.tablecloth
            ? "tablecloth"
            : "hard surface"
          : undefined
      ),
      spawn,
      light,
    };
  }, [eps]);

  return (
    <Box>
      <Heading size="lg">Dataset statistics</Heading>
      <Text color={c.textDim} fontSize="sm" mt={1}>
        Computed live from the loaded set&apos;s per-episode randomization record.
      </Text>

      {datasets.length > 1 && (
        <HStack mt={4} gap={2}>
          <Text color={c.textDim} fontSize="sm">
            Dataset:
          </Text>
          <select
            style={selectStyle}
            value={dsId ?? ""}
            onChange={(e) => {
              setDsId(e.target.value);
              setParams({ d: e.target.value });
            }}
          >
            {datasets.map((x) => (
              <option key={x.id} value={x.id}>
                {x.id}
              </option>
            ))}
          </select>
        </HStack>
      )}

      {!d ? (
        <Text color={c.textDim} py={8}>
          Loading…
        </Text>
      ) : (
        <>
          <StatTiles
            tiles={[
              { value: String(d.n), label: "episodes in this set" },
              { value: d.okPct === null ? "—" : `${d.okPct.toFixed(0)}%`, label: "success rate" },
              { value: `${d.meanLen.toFixed(1)} s`, label: "mean episode length" },
              {
                value: audit ? `${(100 * audit.rejection_rate).toFixed(1)}%` : "—",
                label: audit
                  ? `audit rejection (${audit.warn} warn / ${audit.label_flags} flags)`
                  : "not audited",
              },
            ]}
          />

          <SimpleGrid columns={{ base: 1, lg: 2 }} gap={4} mt={2}>
            {d.spawn.length > 0 && (
              <SpawnScatter title="Cup spawn (m, env-local) by outcome" pts={d.spawn} />
            )}
            {d.outcomes.length > 0 && <CategoryBars title="Observed outcome" data={d.outcomes} />}
            {d.failureModes.length > 1 && (
              <CategoryBars title="Injected failure mode" data={d.failureModes} />
            )}
            {d.strategies.length > 1 && <CategoryBars title="Grasp strategy" data={d.strategies} />}
            {d.tablecloth.length > 1 && <CategoryBars title="Table surface" data={d.tablecloth} />}
            {d.hdris.length > 0 && (
              <CategoryBars title="Episodes per kitchen backdrop (HDRI)" data={d.hdris} />
            )}
            {d.textures.length > 0 && (
              <CategoryBars title="Episodes per table texture" data={d.textures} />
            )}
            {d.scale.length > 0 && <Histogram title="Cup scale" values={d.scale} />}
            {d.mass.length > 0 && <Histogram title="Cup mass (kg)" values={d.mass} unit=" kg" />}
            {d.friction.length > 0 && (
              <Histogram title="Static friction (cup)" values={d.friction} />
            )}
            {d.light.length > 0 && (
              <Histogram
                title="Key-light color temperature (K)"
                values={d.light}
                fmt={(v) => String(Math.round(v))}
                unit=" K"
              />
            )}
          </SimpleGrid>
        </>
      )}
    </Box>
  );
}
