import React from 'react';
import { Statistic, Typography } from 'antd';

const { Text } = Typography;

interface StatCardProps {
  icon: React.ReactNode;
  value: number | string;
  suffix?: string;
  label: string;
  color?: string;
  className?: string;
  style?: React.CSSProperties;
}

const StatCard: React.FC<StatCardProps> = ({
  icon, value, suffix, label, color = '#3b82f6', className, style,
}) => {
  return (
    <div
      className={`card-lift ${className || ''}`}
      style={{
        background: 'var(--surface-base)',
        borderRadius: 'var(--radius-lg)',
        boxShadow: 'var(--shadow-sm)',
        padding: '20px 24px',
        borderTop: `3px solid ${color}`,
        transition: 'box-shadow var(--transition-base), transform var(--transition-base)',
        ...style,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
        <div
          style={{
            width: 40, height: 40, borderRadius: 12,
            background: `${color}15`,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            color, fontSize: 18, flexShrink: 0,
          }}
        >
          {icon}
        </div>
        <div style={{ minWidth: 0 }}>
          <Statistic value={value} suffix={suffix} valueStyle={{ color, fontSize: 26, fontWeight: 700, lineHeight: 1.2 }} />
          <Text type="secondary" style={{ fontSize: 12 }}>{label}</Text>
        </div>
      </div>
    </div>
  );
};

export default StatCard;
