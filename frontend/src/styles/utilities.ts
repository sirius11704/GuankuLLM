/**
 * Shared style utilities for GuankuLLM
 *
 * Replaces repeated inline CSS with typed, consistent factory functions.
 * All values reference CSS custom properties from tokens.css when possible,
 * falling back to design-token-aligned hardcoded values for inline use.
 */

type Depth = 'flat' | 'elevated' | 'overlay';

const shadowMap: Record<Depth, string> = {
  flat: 'var(--shadow-xs)',
  elevated: 'var(--shadow-md)',
  overlay: 'var(--shadow-xl)',
};

/**
 * Surface card — the primary content container.
 */
export function surfaceCard(depth: Depth = 'elevated'): React.CSSProperties {
  return {
    background: 'var(--surface-base)',
    borderRadius: 'var(--radius-lg)',
    boxShadow: shadowMap[depth],
    border: depth === 'flat' ? '1px solid var(--color-gray-100)' : 'none',
    transition: 'box-shadow var(--transition-base), transform var(--transition-base)',
  };
}

/**
 * Interactive card with hover lift effect.
 */
export function interactiveCard(): React.CSSProperties {
  return {
    background: 'var(--surface-base)',
    borderRadius: 'var(--radius-lg)',
    boxShadow: 'var(--shadow-xs)',
    border: '1px solid var(--color-gray-100)',
    cursor: 'pointer',
    transition: 'all var(--transition-base)',
  };
}

/** Hover style to be applied via CSS-in-JS or className */
export const interactiveCardHover: React.CSSProperties = {
  boxShadow: 'var(--shadow-md)',
  borderColor: 'var(--color-gray-200)',
  transform: 'translateY(-2px)',
};

/**
 * Stat/metric card with colored accent top border.
 */
export function statCard(accentColor: string): React.CSSProperties {
  return {
    borderRadius: 'var(--radius-lg)',
    boxShadow: 'var(--shadow-sm)',
    borderTop: `3px solid ${accentColor}`,
    transition: 'box-shadow var(--transition-base), transform var(--transition-base)',
  };
}

/**
 * Consistent page-level container.
 */
export function pageContainer(isMobile: boolean): React.CSSProperties {
  return {
    padding: isMobile ? 12 : 24,
    background: 'var(--surface-ground)',
    minHeight: '100%',
  };
}

/**
 * Page toolbar / header bar with title and actions.
 */
export function pageToolbar(isMobile: boolean): React.CSSProperties {
  return {
    marginBottom: 24,
    display: 'flex',
    flexDirection: isMobile ? 'column' : 'row',
    justifyContent: 'space-between',
    alignItems: isMobile ? 'stretch' : 'center',
    gap: 12,
  };
}

/**
 * Gradient hero banner for page tops.
 */
export function heroBanner(gradient: string): React.CSSProperties {
  return {
    background: gradient,
    borderRadius: 'var(--radius-xl)',
    padding: 'var(--space-8)',
    color: '#ffffff',
    marginBottom: 24,
  };
}

/**
 * Glassmorphism panel.
 */
export function glassPanel(): React.CSSProperties {
  return {
    background: 'rgba(255, 255, 255, 0.88)',
    backdropFilter: 'blur(20px) saturate(180%)',
    WebkitBackdropFilter: 'blur(20px) saturate(180%)',
    border: '1px solid rgba(255, 255, 255, 0.3)',
    borderRadius: 'var(--radius-xl)',
  };
}

/**
 * Section title with left accent bar.
 */
export function sectionTitle(color: string = '#3b82f6'): React.CSSProperties {
  return {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    marginBottom: 16,
    fontWeight: 600,
    fontSize: 'var(--text-base)',
    color: 'var(--color-gray-800)',
  };
}

export function sectionTitleBar(color: string = '#3b82f6'): React.CSSProperties {
  return {
    width: 3,
    height: 18,
    background: color,
    borderRadius: 2,
  };
}

/**
 * Subtle background for nested content areas.
 */
export function insetPanel(): React.CSSProperties {
  return {
    background: 'var(--surface-sunken)',
    borderRadius: 'var(--radius-md)',
    padding: 'var(--space-4)',
  };
}

/**
 * Flex-centered container.
 */
export function flexCenter(gap: number = 8): React.CSSProperties {
  return {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap,
  };
}

/**
 * Flex row with space-between.
 */
export function flexBetween(gap: number = 12): React.CSSProperties {
  return {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap,
  };
}

/**
 * Responsive form grid.
 */
export function formGrid(isMobile: boolean): React.CSSProperties {
  return {
    display: 'grid',
    gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr',
    gap: 16,
  };
}

/**
 * Color accent mapping for consistent semantic usage.
 */
export const ACCENT = {
  brand: '#3b82f6',
  success: '#10b981',
  warning: '#f59e0b',
  danger: '#ef4444',
  info: '#6366f1',
  purple: '#8b5cf6',
  cyan: '#06b6d4',
} as const;

/**
 * Consistent status tag colors.
 */
export const STATUS_COLORS: Record<string, string> = {
  pending: 'var(--color-warning)',
  in_progress: 'var(--color-brand-500)',
  completed: 'var(--color-success)',
  delayed: 'var(--color-danger)',
  cancelled: 'var(--color-gray-400)',
  active: 'var(--color-success)',
  inactive: 'var(--color-gray-400)',
};

/**
 * Page section spacer.
 */
export function sectionSpacer(size: number = 24): React.CSSProperties {
  return { marginBottom: size };
}

/**
 * Subtle divider line.
 */
export function subtleDivider(): React.CSSProperties {
  return {
    border: 'none',
    borderTop: '1px solid var(--color-gray-100)',
    margin: 'var(--space-6) 0',
  };
}

/**
 * Number formatting helper for stat display.
 */
export function formatStatNumber(value: number): string {
  if (value >= 10000) {
    return `${(value / 10000).toFixed(1)}万`;
  }
  if (value >= 1000) {
    return `${(value / 1000).toFixed(1)}k`;
  }
  return String(value);
}
