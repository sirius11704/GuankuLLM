import React from 'react';
import { Typography, Space, Grid } from 'antd';

const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

interface PageHeaderProps {
  title: string;
  subtitle?: string;
  extra?: React.ReactNode;
  style?: React.CSSProperties;
}

const PageHeader: React.FC<PageHeaderProps> = ({ title, subtitle, extra, style }) => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  return (
    <div
      style={{
        marginBottom: 24,
        display: 'flex',
        flexDirection: isMobile ? 'column' : 'row',
        justifyContent: 'space-between',
        alignItems: isMobile ? 'stretch' : 'center',
        gap: 12,
        ...style,
      }}
    >
      <div>
        <Title level={isMobile ? 4 : 3} style={{ marginBottom: 2, fontWeight: 700 }}>{title}</Title>
        {subtitle && <Text type="secondary">{subtitle}</Text>}
      </div>
      {extra && <Space wrap>{extra}</Space>}
    </div>
  );
};

export default PageHeader;
