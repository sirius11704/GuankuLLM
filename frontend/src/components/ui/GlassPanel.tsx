import React from 'react';

interface GlassPanelProps {
  children: React.ReactNode;
  style?: React.CSSProperties;
  className?: string;
}

const GlassPanel: React.FC<GlassPanelProps> = ({ children, style, className }) => {
  return (
    <div
      className={`entrance-slide-up ${className || ''}`}
      style={{
        background: 'rgba(255,255,255,0.88)',
        backdropFilter: 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: 'blur(20px) saturate(180%)',
        border: '1px solid rgba(255,255,255,0.3)',
        borderRadius: 'var(--radius-xl)',
        boxShadow: 'var(--shadow-lg)',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

export default GlassPanel;
