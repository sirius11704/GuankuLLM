import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import 'dayjs/locale/zh-cn'
import './styles/tokens.css'
import './index.css'
import App from './App.tsx'

const themeConfig = {
  token: {
    colorPrimary: '#3b82f6',
    colorSuccess: '#10b981',
    colorWarning: '#f59e0b',
    colorError: '#ef4444',
    colorInfo: '#6366f1',
    borderRadius: 10,
    fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, 'Noto Sans', sans-serif",
    fontSize: 15,
    colorBgContainer: '#ffffff',
    colorBgLayout: '#f2f3f7',
    colorBgElevated: '#ffffff',
    colorText: '#1f2937',
    colorTextSecondary: '#6b7280',
    colorBorder: '#e5e7eb',
    colorBorderSecondary: '#f3f4f6',
    boxShadow: '0 4px 12px -2px rgba(0, 0, 0, 0.05), 0 2px 6px -1px rgba(0, 0, 0, 0.03)',
    boxShadowSecondary: '0 10px 24px -4px rgba(0, 0, 0, 0.06), 0 4px 12px -2px rgba(0, 0, 0, 0.03)',
    lineHeight: 1.5,
    controlHeight: 38,
    controlHeightLG: 44,
    controlHeightSM: 30,
    paddingContentHorizontal: 24,
    paddingContentVertical: 20,
    wireframe: false,
  },
  components: {
    Card: {
      borderRadiusLG: 14,
      paddingLG: 24,
    },
    Table: {
      headerBg: '#f8fafc',
      headerColor: '#4b5563',
      rowHoverBg: '#f8fafc',
      borderRadiusLG: 12,
    },
    Menu: {
      darkItemBg: 'transparent',
      darkItemSelectedBg: 'rgba(59, 130, 246, 0.14)',
      darkItemHoverBg: 'rgba(255, 255, 255, 0.06)',
      itemBorderRadius: 8,
      darkItemColor: '#cbd5e1',
      darkItemSelectedColor: '#ffffff',
      subMenuItemBg: 'transparent',
    },
    Button: {
      borderRadius: 8,
      borderRadiusLG: 10,
      borderRadiusSM: 6,
      controlHeight: 38,
      controlHeightLG: 44,
      controlHeightSM: 30,
      fontWeight: 500,
    },
    Tag: {
      borderRadiusSM: 6,
    },
    Modal: {
      borderRadiusLG: 16,
      paddingLG: 24,
    },
    Input: {
      borderRadius: 8,
      borderRadiusLG: 10,
      controlHeight: 38,
      controlHeightLG: 44,
    },
    Select: {
      borderRadius: 8,
      borderRadiusLG: 10,
    },
    Tabs: {
      cardGutter: 4,
      borderRadiusLG: 10,
    },
    FloatButton: {
      borderRadiusLG: 16,
    },
    Statistic: {
      contentFontSize: 28,
    },
    Layout: {
      bodyBg: '#f2f3f7',
      headerBg: 'rgba(255, 255, 255, 0.80)',
      siderBg: '#0f172a',
    },
  },
};

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider locale={zhCN} theme={themeConfig}>
      <App />
    </ConfigProvider>
  </StrictMode>,
)
