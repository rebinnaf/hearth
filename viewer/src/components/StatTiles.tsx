import { Box, SimpleGrid, Text } from "@chakra-ui/react";
import { c } from "../theme";

export type Tile = { value: string; label: string };

export function StatTiles({ tiles, columns = 4 }: { tiles: Tile[]; columns?: number }) {
  return (
    <SimpleGrid columns={{ base: 2, md: columns }} gap={3} my={4}>
      {tiles.map((t) => (
        <Box
          key={t.label}
          bg={c.panel}
          borderWidth="1px"
          borderColor={c.border}
          borderRadius="lg"
          p={4}
        >
          <Text fontSize="1.6rem" fontWeight="bold" lineHeight="1.1">
            {t.value}
          </Text>
          <Text fontSize="xs" color={c.textDim} mt={1}>
            {t.label}
          </Text>
        </Box>
      ))}
    </SimpleGrid>
  );
}
