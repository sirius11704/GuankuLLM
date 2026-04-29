import React from 'react';
import { Tabs, Grid } from 'antd';
import { DatabaseOutlined, TeamOutlined } from '@ant-design/icons';
import KnowledgeBase from './KnowledgeBase';
import SupplierModule from './SupplierModule';

const { useBreakpoint } = Grid;

const DatabaseModule: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  const items = [
    {
      key: '1',
      label: (
        <span>
          <DatabaseOutlined />
          知识库管理
        </span>
      ),
      children: <KnowledgeBase />,
    },
    {
      key: '2',
      label: (
        <span>
          <TeamOutlined />
          供应商管理库
        </span>
      ),
      children: <SupplierModule />,
    },
  ];

  return (
    <div style={{ background: '#fff', minHeight: '100%' }}>
      <Tabs
        defaultActiveKey="1"
        items={items}
        centered={isMobile}
        tabPosition="top"
        tabBarGutter={isMobile ? 8 : 24}
        tabBarStyle={{
          paddingLeft: isMobile ? 12 : 24,
          paddingRight: isMobile ? 12 : 0,
          marginBottom: isMobile ? 12 : 16,
        }}
      />
    </div>
  );
};

export default DatabaseModule;
