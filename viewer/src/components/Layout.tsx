import { Box, Flex, HStack, Text } from "@chakra-ui/react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { c } from "../theme";

const TABS = [
  { to: "/", label: "Overview", end: true },
  { to: "/browse", label: "Browse" },
  { to: "/stats", label: "Stats" },
];

function Tab({ to, label, end }: { to: string; label: string; end?: boolean }) {
  return (
    <NavLink to={to} end={end} style={{ textDecoration: "none" }}>
      {({ isActive }) => (
        <Box
          px={3}
          py={1.5}
          borderRadius="md"
          fontSize="sm"
          fontWeight="medium"
          color={isActive ? c.text : c.textDim}
          bg={isActive ? c.panelHi : "transparent"}
          borderWidth="1px"
          borderColor={isActive ? c.border : "transparent"}
          _hover={{ color: c.text }}
        >
          {label}
        </Box>
      )}
    </NavLink>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  return (
    <Box minH="100vh" bg={c.bg} color={c.text}>
      <Flex
        as="header"
        align="center"
        justify="space-between"
        px={{ base: 4, md: 8 }}
        py={3}
        borderBottomWidth="1px"
        borderColor={c.border}
        position="sticky"
        top={0}
        bg={c.bg}
        zIndex={10}
      >
        <HStack gap={2}>
          <Box w={3} h={3} borderRadius="sm" bg={c.accent} />
          <Text fontWeight="bold" letterSpacing="tight">
            hearth
          </Text>
          <Text color={c.textDim} fontSize="sm">
            dataset viewer
          </Text>
        </HStack>
        <HStack gap={1}>
          {TABS.map((t) => (
            <Tab key={t.to} {...t} />
          ))}
        </HStack>
      </Flex>
      <Box as="main" px={{ base: 4, md: 8 }} py={6} maxW="1200px" mx="auto">
        {children}
      </Box>
    </Box>
  );
}
