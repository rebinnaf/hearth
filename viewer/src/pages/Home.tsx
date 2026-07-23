import { Box, Heading, HStack, Link as CLink, Table, Text } from "@chakra-ui/react";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { StatTiles } from "../components/StatTiles";
import { c } from "../theme";
import { DATASET_TITLES, type DatasetEntry } from "../types";

const CODE = `# scenario-as-code — the API these datasets are generated with
scene = hearth.scene("tabletop")
scene.spawn("mug", scale=(0.55, 0.72), mass_kg=(0.2, 0.5))
scene.randomize(lighting=..., textures=..., cameras=2)
scene.generate(episodes=5_000, failures=0.3, format="lerobot")`;

function DatasetTable() {
  const [items, setItems] = useState<DatasetEntry[]>([]);
  useEffect(() => {
    fetch("/data/index.json")
      .then((r) => r.json())
      .then((d) => setItems(d.datasets ?? []));
  }, []);
  if (!items.length) return null;

  return (
    <Box bg={c.panel} borderWidth="1px" borderColor={c.border} borderRadius="lg" p={5} mt={8}>
      <Heading size="md" mb={4}>
        Browsable datasets
      </Heading>
      <Box overflowX="auto">
        <Table.Root size="sm" interactive>
          <Table.Header>
            <Table.Row>
              {["Dataset", "Episodes", "Frames", "Cams @ fps", "Labels", "Params", "Audit"].map(
                (h) => (
                  <Table.ColumnHeader key={h} color={c.textDim}>
                    {h}
                  </Table.ColumnHeader>
                )
              )}
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {items.map((d) => (
              <Table.Row key={d.id}>
                <Table.Cell>
                  <CLink asChild color={c.accent}>
                    <RouterLink to={`/browse?ds=${d.id}`}>
                      {DATASET_TITLES[d.id] ?? d.id}
                    </RouterLink>
                  </CLink>
                </Table.Cell>
                <Table.Cell>{d.episodes.toLocaleString()}</Table.Cell>
                <Table.Cell>{d.frames.toLocaleString()}</Table.Cell>
                <Table.Cell>
                  {d.cams.length} @ {d.fps}
                </Table.Cell>
                <Table.Cell>{d.labeled ? `✓ (${d.failures} fail)` : "—"}</Table.Cell>
                <Table.Cell>{d.has_params ? "✓" : "—"}</Table.Cell>
                <Table.Cell>
                  {d.audit ? `✓ ${(100 * d.audit.rejection_rate).toFixed(0)}% rej` : "—"}
                </Table.Cell>
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Box>
      <Text mt={3} fontSize="xs" color={c.textDim}>
        The viewer opens any LeRobotDataset v3 — external sets prepped with{" "}
        <Text as="code">build_viewer_data.py</Text> appear here automatically.
      </Text>
    </Box>
  );
}

export default function Home() {
  return (
    <Box>
      <Box maxW="760px">
        <Heading size="2xl" lineHeight="1.15" letterSpacing="tight">
          Photorealistic robot manipulation data,{" "}
          <Text as="em" color={c.accent} fontStyle="normal">
            generated on demand
          </Text>
        </Heading>
        <Text color={c.textDim} mt={4} fontSize="md">
          Domain-randomized Franka cup-manipulation episodes rendered with RTX path tracing in Isaac
          Sim, exported LeRobot-v3-native, with every randomization parameter recorded per episode —
          filter by the world, not just the outcome.
        </Text>
        <HStack mt={5} gap={3}>
          <CLink asChild>
            <RouterLink to="/browse">
              <Box
                bg={c.accent}
                color="#0b1220"
                fontWeight="semibold"
                px={4}
                py={2}
                borderRadius="md"
                fontSize="sm"
              >
                Browse episodes →
              </Box>
            </RouterLink>
          </CLink>
          <CLink asChild color={c.text}>
            <RouterLink to="/stats">
              <Box
                borderWidth="1px"
                borderColor={c.border}
                px={4}
                py={2}
                borderRadius="md"
                fontSize="sm"
              >
                Dataset stats
              </Box>
            </RouterLink>
          </CLink>
        </HStack>
        <Box
          as="pre"
          mt={6}
          p={4}
          bg="#0a0b0e"
          borderWidth="1px"
          borderColor={c.border}
          borderRadius="lg"
          fontSize="xs"
          overflowX="auto"
          color={c.textDim}
          fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
        >
          {CODE}
        </Box>
      </Box>

      <StatTiles
        columns={5}
        tiles={[
          { value: "5,100+", label: "episodes generated" },
          { value: "2.9 M", label: "frames" },
          { value: "35%", label: "labeled failures (injected)" },
          { value: "$1.40", label: "per 1,000 episodes" },
          { value: "1,390", label: "frames/s decode" },
        ]}
      />

      <DatasetTable />
    </Box>
  );
}
