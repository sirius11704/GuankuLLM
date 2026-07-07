import React from 'react';
import { Card, Typography, Grid } from 'antd';

const { Text } = Typography;
const { useBreakpoint } = Grid;

interface SectionCardProps {
  title?: React.ReactNode;
  extra?: React.ReactNode;
  accentColor?: string;
  children: React.ReactNode;
  style?: React.CSSProperties;
  bodyStyle?: React.CSSProperties;
}

const SectionCard: React.FC<SectionCardProps> = ({ title, extra, accentColor, children, style, bodyStyle }) => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  const cardTitle = title ? (
    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
      {accentColor && <div style={{ width: 3, height: 16, background: accentColor, borderRadius: 2, flexShrink: 0 }} />}
      {typeof title === 'string' ? <Text strong>{title}</Text> : title}
    </div>
  ) : undefined;

  return (
    <Card
      title={cardTitle}
      extra={extra}
      style={{ borderRadius: 'var(--radius-lg)', boxShadow: 'var(--shadow-sm)', border: 'none', ...style }}
      styles={{ body: { padding: isMobile ? 16 : 24, ...bodyStyle } }}
    >
      {children}
    </Card>
  );
};

export default SectionCard;
