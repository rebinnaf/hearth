import {
  Badge,
  Box,
  Flex,
  Heading,
  HStack,
  Image,
  Portal,
  SimpleGrid,
  Table,
  Text,
} from "@chakra-ui/react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { c } from "../theme";
import type { Episode, Manifest } from "../types";

const DEFAULT_DS = "lift-cup-demo-v2";
const pad = (n: number) => String(n).padStart(5, "0");

function rgb(v: unknown): string | null {
  if (!Array.isArray(v) || v.length !== 3) return null;
  const [r, g, b] = v.map((x) => Math.round(Number(x) * 255));
  return `rgb(${r},${g},${b})`;
}

function fmtVal(v: unknown): string {
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(3);
  if (Array.isArray(v)) return v.map(fmtVal).join(", ");
  if (typeof v === "object" && v !== null)
    return Object.entries(v)
      .map(([k, x]) => `${k}: ${fmtVal(x)}`)
      .join(" · ");
  return String(v);
}

const selectStyle: React.CSSProperties = {
  background: c.panelHi,
  color: c.text,
  border: `1px solid ${c.border}`,
  borderRadius: 6,
  padding: "5px 8px",
  fontSize: 13,
  width: "100%",
};

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Box>
      <Text fontSize="xs" color={c.textDim} mb={1}>
        {label}
      </Text>
      {children}
    </Box>
  );
}

export default function Browse() {
  const [params] = useSearchParams();
  const ds = params.get("ds") ?? DEFAULT_DS;
  const base = `/data/${ds}`;

  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [outcome, setOutcome] = useState("all");
  const [mode, setMode] = useState("all");
  const [texture, setTexture] = useState("all");
  const [maxScale, setMaxScale] = useState(1);
  const [open, setOpen] = useState<Episode | null>(null);

  useEffect(() => {
    setManifest(null);
    fetch(`${base}/episodes.json`)
      .then((r) => r.json())
      .then(setManifest);
  }, [base]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const textures = useMemo(() => {
    const s = new Set<string>();
    for (const ep of manifest?.episodes ?? []) {
      const t = ep.params?.table_texture;
      if (typeof t === "string") s.add(t);
    }
    return [...s].sort();
  }, [manifest]);

  const modes = useMemo(
    () => [...new Set((manifest?.episodes ?? []).map((e) => e.failure_mode ?? "none"))].sort(),
    [manifest]
  );

  const nFailures = useMemo(
    () => (manifest?.episodes ?? []).filter((e) => !e.success).length,
    [manifest]
  );

  const filtered = useMemo(() => {
    return (manifest?.episodes ?? []).filter((ep) => {
      if (outcome === "success" && !ep.success) return false;
      if (outcome === "failure" && ep.success) return false;
      if (mode !== "all" && (ep.failure_mode ?? "none") !== mode) return false;
      if (texture !== "all" && ep.params?.table_texture !== texture) return false;
      if (Number(ep.params?.cup_scale ?? 0) > maxScale) return false;
      return true;
    });
  }, [manifest, outcome, mode, texture, maxScale]);

  if (!manifest)
    return (
      <Text color={c.textDim} py={10}>
        Loading {ds}…
      </Text>
    );

  return (
    <Flex gap={6} align="flex-start" direction={{ base: "column", md: "row" }}>
      <Box
        w={{ base: "100%", md: "220px" }}
        flexShrink={0}
        bg={c.panel}
        borderWidth="1px"
        borderColor={c.border}
        borderRadius="lg"
        p={4}
        position={{ md: "sticky" }}
        top={{ md: "80px" }}
      >
        <Heading size="sm" mb={3}>
          Filters
        </Heading>
        <Flex direction="column" gap={4}>
          <Field label="Outcome">
            <select
              style={selectStyle}
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
            >
              <option value="all">All</option>
              <option value="success">Success</option>
              <option value="failure">Failure ({nFailures})</option>
            </select>
          </Field>
          {modes.length > 1 && (
            <Field label="Failure mode">
              <select style={selectStyle} value={mode} onChange={(e) => setMode(e.target.value)}>
                <option value="all">All</option>
                {modes.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </Field>
          )}
          {textures.length > 0 && (
            <Field label="Table texture">
              <select
                style={selectStyle}
                value={texture}
                onChange={(e) => setTexture(e.target.value)}
              >
                <option value="all">All</option>
                {textures.map((t) => (
                  <option key={t} value={t}>
                    {t.replace(".jpg", "")}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label={`Cup scale ≤ ${maxScale.toFixed(2)}`}>
            <input
              type="range"
              min={0.55}
              max={1}
              step={0.01}
              value={maxScale}
              onChange={(e) => setMaxScale(Number(e.target.value))}
              style={{ width: "100%" }}
            />
          </Field>
          <Text fontSize="xs" color={c.textDim}>
            {filtered.length} / {manifest.episodes.length} episodes
          </Text>
        </Flex>
      </Box>

      <Box flex={1} w="100%">
        {filtered.length === 0 ? (
          <Box
            bg={c.panel}
            borderWidth="1px"
            borderColor={c.border}
            borderRadius="lg"
            p={8}
            textAlign="center"
          >
            <Text fontWeight="semibold">No episodes match these filters.</Text>
            <Text color={c.textDim} fontSize="sm" mt={2}>
              This set contains {nFailures} failure episodes.
            </Text>
          </Box>
        ) : (
          <SimpleGrid columns={{ base: 2, sm: 3, lg: 4 }} gap={3}>
            {filtered.map((ep) => (
              <Box
                key={ep.episode_index}
                borderWidth="1px"
                borderColor={c.border}
                borderRadius="lg"
                overflow="hidden"
                cursor="pointer"
                bg={c.panel}
                onClick={() => setOpen(ep)}
                _hover={{ borderColor: c.accent }}
              >
                <Image
                  src={`${base}/thumbs/ep${pad(ep.episode_index)}.jpg`}
                  alt={`episode ${ep.episode_index}`}
                  loading="lazy"
                  w="100%"
                  aspectRatio={1}
                  objectFit="cover"
                />
                <HStack justify="space-between" px={2} py={1.5}>
                  <Text fontSize="xs" color={c.textDim}>
                    #{ep.episode_index}
                  </Text>
                  {typeof ep.success === "boolean" &&
                    (ep.success ? (
                      <Badge bg={c.ok} color="#062015" size="sm">
                        success
                      </Badge>
                    ) : (
                      <Badge bg={c.fail} color="#2a0808" size="sm">
                        {ep.failure_mode ?? "failure"}
                      </Badge>
                    ))}
                </HStack>
              </Box>
            ))}
          </SimpleGrid>
        )}
      </Box>

      {open && (
        <Portal>
          <Flex
            position="fixed"
            inset={0}
            bg="rgba(0,0,0,0.72)"
            align="center"
            justify="center"
            p={4}
            zIndex={50}
            onClick={() => setOpen(null)}
          >
            <Box
              bg={c.panel}
              borderWidth="1px"
              borderColor={c.border}
              borderRadius="xl"
              maxW="900px"
              w="100%"
              maxH="90vh"
              overflowY="auto"
              p={5}
              onClick={(e) => e.stopPropagation()}
            >
              <Flex justify="space-between" align="center" mb={4}>
                <Heading size="md">
                  episode {open.episode_index} · {open.length_s}s ·{" "}
                  <Text as="span" color={open.success ? c.ok : c.fail}>
                    {open.success ? "success" : `failure (${open.failure_mode})`}
                  </Text>
                </Heading>
                <Box
                  as="button"
                  onClick={() => setOpen(null)}
                  borderWidth="1px"
                  borderColor={c.border}
                  borderRadius="md"
                  px={3}
                  py={1}
                  fontSize="sm"
                >
                  Close
                </Box>
              </Flex>
              <SimpleGrid columns={{ base: 1, sm: 2 }} gap={3} mb={4}>
                {open.cams.map((cam) => (
                  <Box key={cam}>
                    <video
                      src={`${base}/clips/ep${pad(open.episode_index)}_${cam}.mp4`}
                      autoPlay
                      loop
                      muted
                      controls
                      playsInline
                      style={{ width: "100%", borderRadius: 8, background: "#000" }}
                    />
                    <Text fontSize="xs" color={c.textDim} mt={1}>
                      {cam}
                    </Text>
                  </Box>
                ))}
              </SimpleGrid>
              <Box overflowX="auto">
                <Table.Root size="sm">
                  <Table.Body>
                    {Object.entries(open.params ?? {}).map(([k, v]) => (
                      <Table.Row key={k}>
                        <Table.Cell color={c.textDim} whiteSpace="nowrap">
                          {k}
                        </Table.Cell>
                        <Table.Cell>
                          <HStack gap={2}>
                            {k === "cup_color_rgb" && rgb(v) && (
                              <Box
                                w={3}
                                h={3}
                                borderRadius="sm"
                                style={{ background: rgb(v)! }}
                                borderWidth="1px"
                                borderColor={c.border}
                              />
                            )}
                            <Text>{fmtVal(v)}</Text>
                          </HStack>
                        </Table.Cell>
                      </Table.Row>
                    ))}
                  </Table.Body>
                </Table.Root>
              </Box>
            </Box>
          </Flex>
        </Portal>
      )}
    </Flex>
  );
}
