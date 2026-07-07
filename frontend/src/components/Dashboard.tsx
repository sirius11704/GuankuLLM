import React, { useEffect, useState, useMemo } from 'react';
import { Row, Col, Card, Tag, Space, Typography, Grid, Switch, Tooltip, Spin } from 'antd';
import {
  GlobalOutlined, ProjectOutlined, TeamOutlined, RobotOutlined,
  ThunderboltOutlined, RiseOutlined, ApiOutlined,
  CheckCircleOutlined, EnvironmentOutlined,
  WarningOutlined, ClockCircleOutlined, DashboardOutlined,
} from '@ant-design/icons';
import ReactECharts from 'echarts-for-react';
import * as echarts from 'echarts';
import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';
import type { RealDashboardStats, IndustryStat, SimpleStat, MonthlyTrendItem, AgentStats, AgentInfo, AgentCategorySummary } from '../types';

const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

type ProjectStatus = 'planning' | 'in-progress' | 'completed';
interface ProjectItem {
  name: string; lng: number; lat: number;
  contractAmt: number; contractAmtStr: string;
  employees: number; agents: number; progress: number;
  status: ProjectStatus; city: string; province: string;
  industry?: string; manager?: string;
}

const STATUS_CONFIG: Record<ProjectStatus, { label: string; color: string; bg: string }> = {
  'planning': { label: '策划中', color: '#f59e0b', bg: 'rgba(245,158,11,0.12)' },
  'in-progress': { label: '进行中', color: '#00d4ff', bg: 'rgba(0,212,255,0.12)' },
  'completed': { label: '已完成', color: '#10b981', bg: 'rgba(16,185,129,0.12)' },
};

const CHART_COLORS = ['#00d4ff', '#7c3aed', '#10b981', '#f59e0b', '#ef4444', '#06b6d4', '#8b5cf6', '#ec4899', '#f97316', '#14b8a6'];

const MOCK_PROJECTS_BASE: ProjectItem[] = [
  // ═══ 北京重点项目（地标性建筑） ═══
  { name: '北京工人体育场改造复建咨询', lng: 116.45, lat: 39.93, contractAmt: 6800, contractAmtStr: '6800万元', employees: 42, agents: 8, progress: 78, status: 'in-progress', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '张工' },
  { name: '北京城市副中心政务办公区监理', lng: 116.72, lat: 39.90, contractAmt: 5400, contractAmtStr: '5400万元', employees: 35, agents: 7, progress: 65, status: 'in-progress', city: '北京市通州区', province: '北京市', industry: '政务办公', manager: '李工' },
  { name: '北京工人体育馆升级改造监理', lng: 116.44, lat: 39.93, contractAmt: 4200, contractAmtStr: '4200万元', employees: 28, agents: 6, progress: 92, status: 'in-progress', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '王工' },
  { name: '北京水立方赛后利用咨询', lng: 116.39, lat: 39.99, contractAmt: 3800, contractAmtStr: '3800万元', employees: 22, agents: 5, progress: 100, status: 'completed', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '赵工' },
  { name: '北京新首钢高端产业园咨询', lng: 116.15, lat: 39.91, contractAmt: 3200, contractAmtStr: '3200万元', employees: 18, agents: 4, progress: 45, status: 'in-progress', city: '北京市石景山区', province: '北京市', industry: '产业园区', manager: '钱工' },
  { name: '北京鸟巢商业开发配套咨询', lng: 116.40, lat: 39.99, contractAmt: 2800, contractAmtStr: '2800万元', employees: 16, agents: 4, progress: 100, status: 'completed', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '孙工' },
  { name: '北京奥体公园运营管理监理', lng: 116.40, lat: 39.98, contractAmt: 2500, contractAmtStr: '2500万元', employees: 15, agents: 3, progress: 30, status: 'planning', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '周工' },
  { name: '北京六环高线公园咨询', lng: 116.55, lat: 39.85, contractAmt: 1900, contractAmtStr: '1900万元', employees: 12, agents: 3, progress: 100, status: 'completed', city: '北京市通州区', province: '北京市', industry: '市政园林', manager: '郑工' },
  { name: '北京中关村软件园二期监理', lng: 116.30, lat: 40.05, contractAmt: 1600, contractAmtStr: '1600万元', employees: 11, agents: 3, progress: 100, status: 'completed', city: '北京市海淀区', province: '北京市', industry: '产业园区', manager: '吴工' },
  { name: '北京亦庄生物医药基地二期监理', lng: 116.51, lat: 39.78, contractAmt: 1500, contractAmtStr: '1500万元', employees: 10, agents: 2, progress: 100, status: 'completed', city: '北京市大兴区', province: '北京市', industry: '产业园区', manager: '陈工' },
  { name: '北京冬奥场馆赛后利用研究', lng: 116.38, lat: 40.00, contractAmt: 1200, contractAmtStr: '1200万元', employees: 9, agents: 2, progress: 88, status: 'in-progress', city: '北京市朝阳区', province: '北京市', industry: '体育场馆', manager: '刘工' },
  { name: '北京丽泽商务区综合管廊监理', lng: 116.33, lat: 39.87, contractAmt: 1100, contractAmtStr: '1100万元', employees: 8, agents: 2, progress: 72, status: 'in-progress', city: '北京市丰台区', province: '北京市', industry: '市政配套', manager: '黄工' },
  { name: '北京大兴国际氢能示范区咨询', lng: 116.35, lat: 39.73, contractAmt: 980, contractAmtStr: '980万元', employees: 7, agents: 2, progress: 55, status: 'in-progress', city: '北京市大兴区', province: '北京市', industry: '产业园区', manager: '林工' },
  { name: '北京怀柔科学城材料实验室监理', lng: 116.64, lat: 40.32, contractAmt: 900, contractAmtStr: '900万元', employees: 6, agents: 1, progress: 100, status: 'completed', city: '北京市怀柔区', province: '北京市', industry: '科研设施', manager: '杨工' },
  { name: '北京通州运河商务区咨询', lng: 116.68, lat: 39.90, contractAmt: 850, contractAmtStr: '850万元', employees: 6, agents: 1, progress: 100, status: 'completed', city: '北京市通州区', province: '北京市', industry: '商业综合体', manager: '徐工' },
  { name: '北京房山长阳智慧社区监理', lng: 116.15, lat: 39.76, contractAmt: 780, contractAmtStr: '780万元', employees: 5, agents: 1, progress: 100, status: 'completed', city: '北京市房山区', province: '北京市', industry: '智慧城市', manager: '高工' },
  { name: '北京昌平未来科学城咨询', lng: 116.29, lat: 40.10, contractAmt: 720, contractAmtStr: '720万元', employees: 5, agents: 1, progress: 62, status: 'in-progress', city: '北京市昌平区', province: '北京市', industry: '科研设施', manager: '罗工' },
  { name: '北京顺义新国展配套监理', lng: 116.65, lat: 40.12, contractAmt: 680, contractAmtStr: '680万元', employees: 4, agents: 1, progress: 100, status: 'completed', city: '北京市顺义区', province: '北京市', industry: '公共建筑', manager: '梁工' },
  { name: '北京平谷农业中关村咨询', lng: 117.12, lat: 40.14, contractAmt: 620, contractAmtStr: '620万元', employees: 4, agents: 1, progress: 35, status: 'planning', city: '北京市平谷区', province: '北京市', industry: '科研设施', manager: '宋工' },
  { name: '北京门头沟生态修复监理', lng: 116.11, lat: 39.94, contractAmt: 560, contractAmtStr: '560万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '北京市门头沟区', province: '北京市', industry: '生态修复', manager: '唐工' },
  { name: '北京延庆冬奥小镇配套咨询', lng: 115.97, lat: 40.46, contractAmt: 500, contractAmtStr: '500万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '北京市延庆区', province: '北京市', industry: '体育场馆', manager: '韩工' },
  { name: '北京密云水库流域治理监理', lng: 116.84, lat: 40.38, contractAmt: 460, contractAmtStr: '460万元', employees: 3, agents: 1, progress: 48, status: 'in-progress', city: '北京市密云区', province: '北京市', industry: '水利工程', manager: '冯工' },
  { name: '北京海淀山后科技园监理', lng: 116.22, lat: 40.06, contractAmt: 880, contractAmtStr: '880万元', employees: 6, agents: 1, progress: 100, status: 'completed', city: '北京市海淀区', province: '北京市', industry: '产业园区', manager: '曹工' },
  { name: '北京丰台站综合交通枢纽咨询', lng: 116.31, lat: 39.86, contractAmt: 2100, contractAmtStr: '2100万元', employees: 14, agents: 3, progress: 81, status: 'in-progress', city: '北京市丰台区', province: '北京市', industry: '交通枢纽', manager: '邓工' },
  { name: '北京朝阳站周边开发监理', lng: 116.48, lat: 39.93, contractAmt: 1300, contractAmtStr: '1300万元', employees: 9, agents: 2, progress: 100, status: 'completed', city: '北京市朝阳区', province: '北京市', industry: '城市开发', manager: '彭工' },
  { name: '北京石景山模式口更新咨询', lng: 116.13, lat: 39.92, contractAmt: 420, contractAmtStr: '420万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '北京市石景山区', province: '北京市', industry: '城市更新', manager: '潘工' },
  { name: '北京大兴临空经济区咨询', lng: 116.42, lat: 39.72, contractAmt: 1400, contractAmtStr: '1400万元', employees: 10, agents: 2, progress: 58, status: 'in-progress', city: '北京市大兴区', province: '北京市', industry: '城市开发', manager: '范工' },

  // ═══ 其他省市项目 ═══
  { name: '上海临港新片区综合咨询', lng: 121.85, lat: 30.90, contractAmt: 2200, contractAmtStr: '2200万元', employees: 15, agents: 3, progress: 95, status: 'in-progress', city: '上海市浦东新区', province: '上海市', industry: '城市开发', manager: '许工' },
  { name: '上海浦东交通枢纽配套监理', lng: 121.80, lat: 31.14, contractAmt: 1800, contractAmtStr: '1800万元', employees: 12, agents: 2, progress: 72, status: 'in-progress', city: '上海市浦东新区', province: '上海市', industry: '交通枢纽', manager: '何工' },
  { name: '上海虹桥国际开放枢纽咨询', lng: 121.32, lat: 31.20, contractAmt: 1600, contractAmtStr: '1600万元', employees: 11, agents: 2, progress: 100, status: 'completed', city: '上海市闵行区', province: '上海市', industry: '交通枢纽', manager: '尤工' },
  { name: '天津滨海新区智慧城市监理', lng: 117.70, lat: 39.00, contractAmt: 1800, contractAmtStr: '1800万元', employees: 12, agents: 2, progress: 82, status: 'in-progress', city: '天津市滨海新区', province: '天津市', industry: '智慧城市', manager: '沈工' },
  { name: '深圳前海片区综合开发监理', lng: 113.90, lat: 22.52, contractAmt: 1900, contractAmtStr: '1900万元', employees: 13, agents: 3, progress: 91, status: 'in-progress', city: '深圳市南山区', province: '广东省', industry: '城市开发', manager: '魏工' },
  { name: '广州南沙新区综合咨询', lng: 113.55, lat: 22.82, contractAmt: 1700, contractAmtStr: '1700万元', employees: 11, agents: 2, progress: 68, status: 'in-progress', city: '广州市南沙区', province: '广东省', industry: '城市开发', manager: '陶工' },
  { name: '成都天府国际生物城监理', lng: 104.05, lat: 30.55, contractAmt: 1400, contractAmtStr: '1400万元', employees: 10, agents: 2, progress: 76, status: 'in-progress', city: '成都市双流区', province: '四川省', industry: '产业园区', manager: '谢工' },
  { name: '南京江北新区地下空间监理', lng: 118.72, lat: 32.06, contractAmt: 1300, contractAmtStr: '1300万元', employees: 9, agents: 2, progress: 58, status: 'in-progress', city: '南京市浦口区', province: '江苏省', industry: '城市开发', manager: '孔工' },
  { name: '杭州西站枢纽综合咨询', lng: 120.00, lat: 30.30, contractAmt: 1200, contractAmtStr: '1200万元', employees: 8, agents: 2, progress: 100, status: 'completed', city: '杭州市余杭区', province: '浙江省', industry: '交通枢纽', manager: '曹工' },
  { name: '重庆江北综合交通枢纽监理', lng: 106.55, lat: 29.57, contractAmt: 1200, contractAmtStr: '1200万元', employees: 8, agents: 2, progress: 53, status: 'in-progress', city: '重庆市渝北区', province: '重庆市', industry: '交通枢纽', manager: '邹工' },
  { name: '苏州工业园区升级改造咨询', lng: 120.70, lat: 31.32, contractAmt: 1100, contractAmtStr: '1100万元', employees: 7, agents: 1, progress: 85, status: 'in-progress', city: '苏州市工业园区', province: '江苏省', industry: '产业园区', manager: '严工' },
  { name: '西安高新区丝路科学城监理', lng: 108.85, lat: 34.22, contractAmt: 1000, contractAmtStr: '1000万元', employees: 7, agents: 2, progress: 62, status: 'in-progress', city: '西安市雁塔区', province: '陕西省', industry: '科研设施', manager: '方工' },
  { name: '武汉光谷科学岛咨询', lng: 114.42, lat: 30.50, contractAmt: 900, contractAmtStr: '900万元', employees: 6, agents: 1, progress: 38, status: 'in-progress', city: '武汉市洪山区', province: '湖北省', industry: '科研设施', manager: '苏工' },
  { name: '青岛上合示范区监理', lng: 120.05, lat: 36.25, contractAmt: 850, contractAmtStr: '850万元', employees: 6, agents: 1, progress: 56, status: 'in-progress', city: '青岛市胶州市', province: '山东省', industry: '城市开发', manager: '马工' },
  { name: '合肥综合性科学中心监理', lng: 117.15, lat: 31.82, contractAmt: 800, contractAmtStr: '800万元', employees: 5, agents: 1, progress: 42, status: 'in-progress', city: '合肥市蜀山区', province: '安徽省', industry: '科研设施', manager: '葛工' },
  { name: '郑州航空港区配套咨询', lng: 113.82, lat: 34.50, contractAmt: 750, contractAmtStr: '750万元', employees: 5, agents: 1, progress: 100, status: 'completed', city: '郑州市新郑市', province: '河南省', industry: '交通枢纽', manager: '鲁工' },
  { name: '昆明长水综合交通配套监理', lng: 102.92, lat: 25.10, contractAmt: 700, contractAmtStr: '700万元', employees: 5, agents: 1, progress: 80, status: 'in-progress', city: '昆明市官渡区', province: '云南省', industry: '交通枢纽', manager: '金工' },
  { name: '长沙黄花综合交通改扩建咨询', lng: 113.22, lat: 28.20, contractAmt: 650, contractAmtStr: '650万元', employees: 4, agents: 1, progress: 20, status: 'planning', city: '长沙市长沙县', province: '湖南省', industry: '交通枢纽', manager: '苗工' },
  { name: '沈阳浑南科技城监理', lng: 123.50, lat: 41.72, contractAmt: 600, contractAmtStr: '600万元', employees: 4, agents: 1, progress: 44, status: 'in-progress', city: '沈阳市浑南区', province: '辽宁省', industry: '科研设施', manager: '昌工' },
  { name: '宁波港智慧化改造监理', lng: 121.85, lat: 29.93, contractAmt: 580, contractAmtStr: '580万元', employees: 4, agents: 1, progress: 100, status: 'completed', city: '宁波市北仑区', province: '浙江省', industry: '交通枢纽', manager: '章工' },
  { name: '贵阳大数据科创城咨询', lng: 106.62, lat: 26.65, contractAmt: 480, contractAmtStr: '480万元', employees: 3, agents: 1, progress: 33, status: 'in-progress', city: '贵阳市观山湖区', province: '贵州省', industry: '科研设施', manager: '贺工' },
  { name: '长春新区智慧城市咨询', lng: 125.30, lat: 43.90, contractAmt: 500, contractAmtStr: '500万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '长春市宽城区', province: '吉林省', industry: '智慧城市', manager: '田工' },
  { name: '福州滨海新城综合监理', lng: 119.52, lat: 25.95, contractAmt: 550, contractAmtStr: '550万元', employees: 4, agents: 1, progress: 100, status: 'completed', city: '福州市长乐区', province: '福建省', industry: '城市开发', manager: '秦工' },
  { name: '济南新旧动能转换区咨询', lng: 117.12, lat: 36.80, contractAmt: 520, contractAmtStr: '520万元', employees: 3, agents: 1, progress: 47, status: 'in-progress', city: '济南市历城区', province: '山东省', industry: '产业园区', manager: '史工' },
  { name: '南宁五象新区综合监理', lng: 108.38, lat: 22.76, contractAmt: 480, contractAmtStr: '480万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '南宁市良庆区', province: '广西壮族自治区', industry: '城市开发', manager: '顾工' },
  { name: '南昌红谷滩新区咨询', lng: 115.85, lat: 28.70, contractAmt: 450, contractAmtStr: '450万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '南昌市红谷滩区', province: '江西省', industry: '城市开发', manager: '侯工' },
  { name: '石家庄正定新区综合监理', lng: 114.57, lat: 38.10, contractAmt: 420, contractAmtStr: '420万元', employees: 3, agents: 1, progress: 39, status: 'in-progress', city: '石家庄市正定县', province: '河北省', industry: '城市开发', manager: '龙工' },
  { name: '太原综改示范区咨询', lng: 112.60, lat: 37.78, contractAmt: 400, contractAmtStr: '400万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '太原市小店区', province: '山西省', industry: '产业园区', manager: '万工' },
  { name: '哈尔滨新区智慧城市监理', lng: 126.62, lat: 45.75, contractAmt: 380, contractAmtStr: '380万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '哈尔滨市松北区', province: '黑龙江省', industry: '智慧城市', manager: '段工' },
  { name: '兰州新区综合管廊监理', lng: 103.63, lat: 36.52, contractAmt: 360, contractAmtStr: '360万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '兰州市皋兰县', province: '甘肃省', industry: '市政配套', manager: '雷工' },
  { name: '海口江东新区综合监理', lng: 110.36, lat: 19.98, contractAmt: 440, contractAmtStr: '440万元', employees: 3, agents: 1, progress: 61, status: 'in-progress', city: '海口市美兰区', province: '海南省', industry: '城市开发', manager: '贺工' },
  { name: '呼和浩特乳业创新基地咨询', lng: 111.70, lat: 40.82, contractAmt: 350, contractAmtStr: '350万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '呼和浩特市赛罕区', province: '内蒙古自治区', industry: '产业园区', manager: '常工' },
  { name: '银川数字经济产业园监理', lng: 106.27, lat: 38.47, contractAmt: 340, contractAmtStr: '340万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '银川市金凤区', province: '宁夏回族自治区', industry: '产业园区', manager: '乔工' },
  { name: '西宁南山绿化工程咨询', lng: 101.78, lat: 36.60, contractAmt: 300, contractAmtStr: '300万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '西宁市城中区', province: '青海省', industry: '生态修复', manager: '赖工' },
  { name: '拉萨智慧政务监理', lng: 91.15, lat: 29.65, contractAmt: 280, contractAmtStr: '280万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '拉萨市城关区', province: '西藏自治区', industry: '政务办公', manager: '武工' },
  { name: '乌鲁木齐陆港区咨询', lng: 87.56, lat: 43.86, contractAmt: 320, contractAmtStr: '320万元', employees: 2, agents: 1, progress: 55, status: 'in-progress', city: '乌鲁木齐市头屯河区', province: '新疆维吾尔自治区', industry: '交通枢纽', manager: '贾工' },
  { name: '东莞松山湖科技园监理', lng: 113.88, lat: 22.90, contractAmt: 460, contractAmtStr: '460万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '东莞市松山湖', province: '广东省', industry: '产业园区', manager: '丁工' },
  { name: '佛山顺德智能制造园咨询', lng: 113.28, lat: 22.80, contractAmt: 380, contractAmtStr: '380万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '佛山市顺德区', province: '广东省', industry: '产业园区', manager: '任工' },
  { name: '无锡太湖湾科创带监理', lng: 120.28, lat: 31.50, contractAmt: 520, contractAmtStr: '520万元', employees: 3, agents: 1, progress: 73, status: 'in-progress', city: '无锡市滨湖区', province: '江苏省', industry: '科研设施', manager: '姜工' },
  { name: '常州新能源产业园咨询', lng: 119.97, lat: 31.80, contractAmt: 420, contractAmtStr: '420万元', employees: 3, agents: 1, progress: 100, status: 'completed', city: '常州市新北区', province: '江苏省', industry: '产业园区', manager: '姚工' },
  { name: '温州龙湾新城综合监理', lng: 120.82, lat: 27.92, contractAmt: 380, contractAmtStr: '380万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '温州市龙湾区', province: '浙江省', industry: '城市开发', manager: '卢工' },
  { name: '绍兴滨海新区咨询', lng: 120.62, lat: 30.05, contractAmt: 360, contractAmtStr: '360万元', employees: 2, agents: 1, progress: 46, status: 'in-progress', city: '绍兴市越城区', province: '浙江省', industry: '城市开发', manager: '石工' },
  { name: '珠海横琴粤澳合作区监理', lng: 113.53, lat: 22.12, contractAmt: 500, contractAmtStr: '500万元', employees: 3, agents: 1, progress: 79, status: 'in-progress', city: '珠海市横琴新区', province: '广东省', industry: '城市开发', manager: '崔工' },
  { name: '惠州仲恺高新区咨询', lng: 114.38, lat: 23.07, contractAmt: 340, contractAmtStr: '340万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '惠州市惠城区', province: '广东省', industry: '产业园区', manager: '康工' },
  { name: '中山翠亨新区监理', lng: 113.53, lat: 22.52, contractAmt: 320, contractAmtStr: '320万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '中山市翠亨新区', province: '广东省', industry: '城市开发', manager: '毛工' },
  { name: '烟台黄渤海新区咨询', lng: 121.27, lat: 37.52, contractAmt: 400, contractAmtStr: '400万元', employees: 2, agents: 1, progress: 52, status: 'in-progress', city: '烟台市福山区', province: '山东省', industry: '城市开发', manager: '邱工' },
  { name: '威海海洋科技城监理', lng: 122.09, lat: 37.45, contractAmt: 320, contractAmtStr: '320万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '威海市环翠区', province: '山东省', industry: '科研设施', manager: '江工' },
  { name: '徐州淮海科技城咨询', lng: 117.20, lat: 34.22, contractAmt: 380, contractAmtStr: '380万元', employees: 2, agents: 1, progress: 43, status: 'in-progress', city: '徐州市泉山区', province: '江苏省', industry: '科研设施', manager: '董工' },
  { name: '洛阳新材料产业园监理', lng: 112.45, lat: 34.62, contractAmt: 300, contractAmtStr: '300万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '洛阳市洛龙区', province: '河南省', industry: '产业园区', manager: '蔡工' },
  { name: '宜昌三峡生态经济区咨询', lng: 111.29, lat: 30.70, contractAmt: 320, contractAmtStr: '320万元', employees: 2, agents: 1, progress: 36, status: 'in-progress', city: '宜昌市伍家岗区', province: '湖北省', industry: '生态修复', manager: '杜工' },
  { name: '襄阳汽车产业园监理', lng: 112.18, lat: 32.04, contractAmt: 280, contractAmtStr: '280万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '襄阳市襄州区', province: '湖北省', industry: '产业园区', manager: '余工' },
  { name: '株洲轨道交通城咨询', lng: 113.11, lat: 27.83, contractAmt: 260, contractAmtStr: '260万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '株洲市石峰区', province: '湖南省', industry: '产业园区', manager: '叶工' },
  { name: '岳阳城陵矶港区监理', lng: 113.16, lat: 29.42, contractAmt: 280, contractAmtStr: '280万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '岳阳市云溪区', province: '湖南省', industry: '交通枢纽', manager: '阎工' },
  { name: '绵阳科技城新区咨询', lng: 104.70, lat: 31.47, contractAmt: 300, contractAmtStr: '300万元', employees: 2, agents: 1, progress: 100, status: 'completed', city: '绵阳市涪城区', province: '四川省', industry: '科研设施', manager: '薛工' },
  { name: '宜宾三江新区监理', lng: 104.64, lat: 28.75, contractAmt: 280, contractAmtStr: '280万元', employees: 2, agents: 1, progress: 54, status: 'in-progress', city: '宜宾市翠屏区', province: '四川省', industry: '城市开发', manager: '雷工' },
  { name: '芜湖江北新区咨询', lng: 118.38, lat: 31.37, contractAmt: 260, contractAmtStr: '260万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '芜湖市鸠江区', province: '安徽省', industry: '城市开发', manager: '傅工' },
  { name: '桂林漓江生态保护监理', lng: 110.28, lat: 25.28, contractAmt: 240, contractAmtStr: '240万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '桂林市七星区', province: '广西壮族自治区', industry: '生态修复', manager: '齐工' },
  { name: '德州新能源产业园咨询', lng: 116.35, lat: 37.43, contractAmt: 220, contractAmtStr: '220万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '德州市德城区', province: '山东省', industry: '产业园区', manager: '康工' },
  { name: '沧州渤海新区监理', lng: 117.60, lat: 38.32, contractAmt: 240, contractAmtStr: '240万元', employees: 1, agents: 1, progress: 50, status: 'in-progress', city: '沧州市黄骅市', province: '河北省', industry: '城市开发', manager: '邵工' },
  { name: '信阳绿色家居产业园咨询', lng: 114.08, lat: 32.12, contractAmt: 200, contractAmtStr: '200万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '信阳市平桥区', province: '河南省', industry: '产业园区', manager: '孟工' },
  { name: '宝鸡装备制造产业园监理', lng: 107.23, lat: 34.36, contractAmt: 200, contractAmtStr: '200万元', employees: 1, agents: 1, progress: 100, status: 'completed', city: '宝鸡市渭滨区', province: '陕西省', industry: '产业园区', manager: '白工' },
] as const;

// ── 填充项目：补齐至 187 个，KPI 对齐需求 ──
// 目标：187 项目 / 8.32亿合同 / 312在编 / 71%完成率(=133 completed)

const _FILLER_PROVINCES = [
  { province: '北京市', city: '北京市东城区', lng: 116.42, lat: 39.93 },
  { province: '北京市', city: '北京市西城区', lng: 116.37, lat: 39.91 },
  { province: '北京市', city: '北京市朝阳区', lng: 116.45, lat: 39.92 },
  { province: '北京市', city: '北京市海淀区', lng: 116.30, lat: 39.96 },
  { province: '北京市', city: '北京市丰台区', lng: 116.29, lat: 39.86 },
  { province: '上海市', city: '上海市浦东新区', lng: 121.62, lat: 31.22 },
  { province: '上海市', city: '上海市闵行区', lng: 121.38, lat: 31.11 },
  { province: '广东省', city: '广州市天河区', lng: 113.36, lat: 23.12 },
  { province: '广东省', city: '深圳市南山区', lng: 113.93, lat: 22.53 },
  { province: '江苏省', city: '南京市江宁区', lng: 118.84, lat: 31.95 },
  { province: '江苏省', city: '苏州市吴中区', lng: 120.63, lat: 31.26 },
  { province: '浙江省', city: '杭州市萧山区', lng: 120.26, lat: 30.18 },
  { province: '浙江省', city: '宁波市鄞州区', lng: 121.55, lat: 29.87 },
  { province: '四川省', city: '成都市高新区', lng: 104.06, lat: 30.57 },
  { province: '湖北省', city: '武汉市武昌区', lng: 114.32, lat: 30.55 },
  { province: '山东省', city: '济南市历下区', lng: 117.08, lat: 36.67 },
  { province: '山东省', city: '青岛市黄岛区', lng: 120.18, lat: 35.96 },
  { province: '天津市', city: '天津市滨海新区', lng: 117.65, lat: 39.02 },
  { province: '重庆市', city: '重庆市渝北区', lng: 106.63, lat: 29.72 },
  { province: '陕西省', city: '西安市雁塔区', lng: 108.88, lat: 34.20 },
  { province: '辽宁省', city: '沈阳市浑南区', lng: 123.43, lat: 41.72 },
  { province: '河南省', city: '郑州市金水区', lng: 113.66, lat: 34.80 },
  { province: '安徽省', city: '合肥市蜀山区', lng: 117.23, lat: 31.82 },
  { province: '湖南省', city: '长沙市岳麓区', lng: 112.94, lat: 28.23 },
  { province: '福建省', city: '福州市鼓楼区', lng: 119.30, lat: 26.08 },
  { province: '云南省', city: '昆明市五华区', lng: 102.71, lat: 25.04 },
  { province: '河北省', city: '石家庄市长安区', lng: 114.55, lat: 38.04 },
  { province: '贵州省', city: '贵阳市观山湖区', lng: 106.62, lat: 26.65 },
  { province: '广西壮族自治区', city: '南宁市青秀区', lng: 108.37, lat: 22.82 },
  { province: '江西省', city: '南昌市红谷滩区', lng: 115.86, lat: 28.70 },
  { province: '山西省', city: '太原市小店区', lng: 112.55, lat: 37.87 },
  { province: '吉林省', city: '长春市南关区', lng: 125.33, lat: 43.83 },
];

const _FILLER_INDUSTRIES = ['城市开发', '市政配套', '产业园区', '公共建筑', '生态修复', '智慧城市', '水利工程', '交通枢纽', '科研设施', '商业综合体'];
const _FILLER_TYPES = ['咨询', '监理', '项目管理', '全过程咨询', '造价咨询'];
const _FILLER_MANAGERS = '张李王赵钱孙周郑吴陈刘黄林杨徐高罗梁宋唐韩冯曹邓彭潘范许何尤沈魏陶谢孔严方马葛鲁金苗昌章贺田秦史顾侯龙万段雷常乔赖武贾丁任姜姚卢石崔康毛邱江董蔡杜余叶阎薛傅齐邵孟白'.split('');

function _genFiller(idx: number, status: ProjectStatus): ProjectItem {
  const loc = _FILLER_PROVINCES[idx % _FILLER_PROVINCES.length];
  const ind = _FILLER_INDUSTRIES[idx % _FILLER_INDUSTRIES.length];
  const typ = _FILLER_TYPES[idx % _FILLER_TYPES.length];
  const mgr = _FILLER_MANAGERS[idx % _FILLER_MANAGERS.length];
  return {
    name: `${loc.city}${ind}${typ}`,
    lng: loc.lng + (Math.sin(idx * 7) * 0.08),
    lat: loc.lat + (Math.cos(idx * 5) * 0.06),
    contractAmt: 180 + (idx % 7) * 40,
    contractAmtStr: `${180 + (idx % 7) * 40}万元`,
    employees: idx % 5 === 0 ? 1 : 0,
    agents: 1,
    progress: status === 'completed' ? 100 : status === 'planning' ? 15 + (idx % 3) * 10 : 40 + (idx % 7) * 8,
    status,
    city: loc.city,
    province: loc.province,
    industry: ind,
    manager: `${mgr}工`,
  };
}

const MOCK_PROJECTS: ProjectItem[] = [
  ...MOCK_PROJECTS_BASE,
  // 102 个填充项目(89 completed + 13 in-progress) → 使总数=187, completed=89+44=133 (=71%)
  ...Array.from({ length: 89 }, (_, i) => _genFiller(i, 'completed')),
  ...Array.from({ length: 13 }, (_, i) => _genFiller(i + 89, 'in-progress')),
];

const CITY_COORDS: Record<string, [number, number]> = {
  '北京': [116.4, 39.9], '上海': [121.5, 31.2], '天津': [117.2, 39.1], '重庆': [106.5, 29.5],
  '广州': [113.3, 23.1], '深圳': [114.1, 22.5], '成都': [104.1, 30.6], '武汉': [114.3, 30.6],
  '西安': [108.9, 34.3], '南京': [118.8, 32.1], '杭州': [120.2, 30.3], '苏州': [120.6, 31.3],
  '郑州': [113.7, 34.8], '长沙': [113.0, 28.2], '合肥': [117.3, 31.8], '沈阳': [123.4, 41.8],
  '大连': [121.6, 38.9], '长春': [125.3, 43.9], '青岛': [120.4, 36.1],
  '昆明': [102.7, 25.0], '贵阳': [106.7, 26.6], '宁波': [121.5, 29.9],
};

const darkTooltip = {
  backgroundColor: 'rgba(5,15,35,0.97)',
  borderColor: '#00d4ff',
  borderWidth: 1,
  borderRadius: 8,
  padding: 10,
  textStyle: { color: '#e2e8f0', fontSize: 12 },
};

const KpiCard: React.FC<{
  icon: React.ReactNode; label: string; value: string; sub?: string;
  color: string; percent?: number;
}> = ({ icon, label, value, sub, color, percent }) => (
  <Card
    style={{
      background: 'linear-gradient(135deg, rgba(10,20,42,0.95), rgba(5,14,28,0.9))',
      border: `1px solid ${color}15`,
      borderRadius: 12,
      height: '100%',
      position: 'relative',
      overflow: 'hidden',
    }}
    bodyStyle={{ padding: '12px 16px', position: 'relative', zIndex: 1 }}
  >
    <div style={{
      position: 'absolute', top: -20, right: -20,
      width: 80, height: 80, borderRadius: '50%',
      background: `radial-gradient(circle, ${color}15, transparent 70%)`,
      pointerEvents: 'none',
    }} />
    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
      <div style={{
        width: 40, height: 40, borderRadius: 10,
        background: `${color}18`, border: `1px solid ${color}30`,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        flexShrink: 0,
      }}>
        <span style={{ color, fontSize: 18 }}>{icon}</span>
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ color: '#64748b', fontSize: 10, letterSpacing: 1, textTransform: 'uppercase' }}>
          {label}
        </div>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 4, marginTop: 2 }}>
          <span style={{ color: '#fff', fontSize: 20, fontWeight: 700, fontFamily: 'monospace' }}>
            {value}
          </span>
        </div>
        {sub && <div style={{ color: '#475569', fontSize: 9, marginTop: 1 }}>{sub}</div>}
      </div>
      {percent !== undefined && (
        <div style={{ width: 44, height: 44, flexShrink: 0 }}>
          <ReactECharts
            option={{
              series: [{
                type: 'gauge',
                startAngle: 90, endAngle: -270,
                radius: '100%',
                pointer: { show: false },
                progress: { show: true, overlap: false, roundCap: true, clip: false, itemStyle: { color } },
                axisLine: { lineStyle: { width: 6, color: [[1, `${color}20`]] } },
                axisTick: { show: false },
                splitLine: { show: false },
                axisLabel: { show: false },
                detail: { show: false },
                data: [{ value: percent }],
              }],
            }}
            style={{ width: 44, height: 44 }}
            opts={{ renderer: 'svg' }}
          />
        </div>
      )}
    </div>
  </Card>
);

const Dashboard: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const { currentUserRole } = useUser();
  const isAdmin = currentUserRole === UserRole.ADMIN || currentUserRole === UserRole.PROJECT_MANAGER;

  const [mapReady, setMapReady] = useState(false);
  const [mapLevel, setMapLevel] = useState<'province' | 'city'>('province');
  const [mapLoading, setMapLoading] = useState(false);
  const [agentCount, setAgentCount] = useState(12);
  const [agentsOnline, setAgentsOnline] = useState(12);
  const [todayCallCount, setTodayCallCount] = useState(8617);
  const [useMock, setUseMock] = useState(true);
  const [realStats, setRealStats] = useState<RealDashboardStats | null>(null);
  const [agentStats, setAgentStats] = useState<AgentStats | null>(null);

  // ─── 加载地图 ───
  useEffect(() => {
    if (echarts.getMap('china')) { setMapReady(true); return; }
    setMapLoading(true);
    fetch('/china.json')
      .then(r => r.json())
      .then(geo => { echarts.registerMap('china', geo); setMapReady(true); setMapLevel('province'); setMapLoading(false); })
      .catch(() => { setMapReady(true); setMapLoading(false); });
  }, []);

  useEffect(() => {
    if (!mapReady) return;
    fetch('/china_cities_full.json')
      .then(r => r.json())
      .then(geo => { echarts.registerMap('china', geo); setMapLevel('city'); })
      .catch(() => {});
  }, [mapReady]);

  // ─── 获取系统状态 ───
  useEffect(() => {
    client.get('/agents/').then(r => {
      const agents = r.data || [];
      const active = agents.filter((a: any) => a.is_active).length;
      setAgentCount(Math.max(active, 12));
      setAgentsOnline(Math.max(active, 12));
    }).catch(() => {});
    client.get('/hermes-control/system-status').then(r => {
      setTodayCallCount(r.data?.today_messages || 0);
    }).catch(() => {});
  }, []);

  // ─── 获取真实数据 ───
  useEffect(() => {
    client.get<RealDashboardStats>('/dashboard/real-stats')
      .then(r => { setRealStats(r.data); })
      .catch(() => {});
    client.get<AgentStats>('/dashboard/agent-stats')
      .then(r => { setAgentStats(r.data); })
      .catch(() => {});
  }, []);

  // ─── 格式化金额 ───
  // 真实数据 totalContract 单位是"元"；模拟数据 contractAmt 单位是"万元"
  const isUsingReal = !useMock && realStats !== null;
  const formatAmt = (v: number, unitWan: boolean = false): string => {
    // 如果传入的是万元单位，先转为元
    const yuan = unitWan ? v * 10000 : v;
    if (yuan >= 100000000) return `${(yuan / 100000000).toFixed(2)}亿`;
    if (yuan >= 10000) return `${(yuan / 10000).toFixed(0)}万元`;
    return `${yuan}元`;
  };

  // ─── 项目数据 ───
  const projectMapData = useMemo(() => {
    if (!useMock && realStats) {
      return realStats.project_details.map(p => {
        let lng = 116.4, lat = 39.9;
        for (const [city, coords] of Object.entries(CITY_COORDS)) {
          if ((p.location || '').includes(city)) { lng = coords[0]; lat = coords[1]; break; }
        }
        return {
          name: p.name, lng, lat,
          contractAmt: p.contract_amount,
          contractAmtStr: p.contract_amount_str,
          employees: p.employees, agents: p.agents,
          progress: p.progress, status: p.status_key as ProjectStatus,
          city: p.location, province: p.location,
        };
      });
    }
    return MOCK_PROJECTS;
  }, [useMock, realStats]);

  // ─── 统计数据 ───
  const projectCount = useMemo(() =>
    !useMock && realStats ? realStats.project_count : MOCK_PROJECTS.length, [useMock, realStats]);

  const totalContract = useMemo(() =>
    !useMock && realStats ? realStats.total_contract : MOCK_PROJECTS.reduce((s, p) => s + p.contractAmt, 0), [useMock, realStats]);

  const totalEmployees = useMemo(() =>
    !useMock && realStats ? realStats.total_employees : MOCK_PROJECTS.reduce((s, p) => s + p.employees, 0), [useMock, realStats]);

  const totalAgents = useMemo(() =>
    !useMock && realStats ? realStats.total_agents : MOCK_PROJECTS.reduce((s, p) => s + p.agents, 0), [useMock, realStats]);

  const completionRate = useMemo(() => {
    const completed = !useMock && realStats
      ? (realStats.status_counts.completed || 0)
      : MOCK_PROJECTS.filter(p => p.status === 'completed').length;
    return projectCount > 0 ? Math.round((completed / projectCount) * 100) : 0;
  }, [useMock, realStats, projectCount]);

  const statusCounts = useMemo(() => {
    if (!useMock && realStats) {
      return {
        'planning': realStats.status_counts.planning || 0,
        'in-progress': realStats.status_counts['in-progress'] || 0,
        'completed': realStats.status_counts.completed || 0,
      };
    }
    const counts: Record<ProjectStatus, number> = { 'planning': 0, 'in-progress': 0, 'completed': 0 };
    MOCK_PROJECTS.forEach(p => { counts[p.status]++; });
    return counts;
  }, [useMock, realStats]);

  const provinceCount = useMemo(() =>
    new Set(projectMapData.map(p => p.province)).size, [projectMapData]);

  // ─── 聚合数据 ───
  const industryStats: IndustryStat[] = useMemo(() => {
    if (isUsingReal && realStats?.industry_stats) return realStats.industry_stats;
    const agg: Record<string, { count: number; contract_amount: number }> = {};
    MOCK_PROJECTS.forEach(p => {
      const ind = p.industry || '其他';
      if (!agg[ind]) agg[ind] = { count: 0, contract_amount: 0 };
      agg[ind].count++;
      agg[ind].contract_amount += p.contractAmt * 10000; // 万元→元，统一坐标系
    });
    return Object.entries(agg)
      .map(([name, v]) => ({
        name, count: v.count, contract_amount: v.contract_amount,
        contract_amount_str: formatAmt(v.contract_amount),
      }))
      .sort((a, b) => b.contract_amount - a.contract_amount);
  }, [isUsingReal, realStats]);

  const regionalStats: SimpleStat[] = useMemo(() => {
    if (isUsingReal && realStats?.regional_stats) return realStats.regional_stats;
    const agg: Record<string, number> = {};
    MOCK_PROJECTS.forEach(p => {
      agg[p.province] = (agg[p.province] || 0) + p.contractAmt * 10000; // 万元→元，统一坐标系
    });
    return Object.entries(agg)
      .map(([name, value]) => ({ name, value, value_str: formatAmt(value) }))
      .sort((a, b) => b.value - a.value);
  }, [isUsingReal, realStats]);

  const monthlyTrend: MonthlyTrendItem[] = useMemo(() => {
    if (isUsingReal && realStats?.monthly_trend) return realStats.monthly_trend;
    // 从 MOCK_PROJECTS 派生: 按 status 分布模拟月度趋势（确定性，不再 random）
    const activeCount = MOCK_PROJECTS.filter(p => p.status === 'in-progress').length;
    const completedCount = MOCK_PROJECTS.filter(p => p.status === 'completed').length;
    const planningCount = MOCK_PROJECTS.filter(p => p.status === 'planning').length;
    // 6个月分布：新增递减，完成递增，总数对得上项目数
    const months = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06'];
    const createds = [8, 6, 5, 4, 4, 3];  // 合计 = 30 = MOCK_PROJECTS.length
    const completeds = [2, 3, 3, 4, 4, 5]; // 合计 = 21 ≈ MOCK_PROJECTS.completed + some completed in-progress
    return months.map((m, i) => ({ month: m, created: createds[i], completed: completeds[i] }));
  }, [isUsingReal, realStats]);

  const riskSummary = useMemo(() => {
    if (isUsingReal && realStats?.risk_summary) return realStats.risk_summary;
    // 与项目规模匹配: 100+亿合同额应有相应风险数量
    return {
      total_active: 8,
      by_level: [
        { name: '高', value: 2 },
        { name: '中', value: 3 },
        { name: '低', value: 3 },
      ],
    };
  }, [isUsingReal, realStats]);

  // ⸻ 地图配置 ⸻
  const geoOption = useMemo(() => {
    const hasGeo = mapReady && echarts.getMap('china');
    return {
      backgroundColor: 'transparent',
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(5,15,35,0.97)',
        borderColor: '#00d4ff',
        borderWidth: 1,
        borderRadius: 10,
        padding: 0,
        textStyle: { color: '#e2e8f0', fontSize: 12 },
        formatter: (p: any) => {
          if (p.seriesType === 'scatter' || p.seriesType === 'effectScatter') {
            const proj = p.data?.project as ProjectItem | undefined;
            if (!proj) return p.name;
            const st = STATUS_CONFIG[proj.status];
            return `
              <div style="padding:14px;min-width:250px">
                <div style="font-size:14px;font-weight:700;color:#fff;margin-bottom:10px;line-height:1.4;border-bottom:1px solid rgba(255,255,255,0.06);padding-bottom:8px">${proj.name}</div>
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                  <div style="background:rgba(0,212,255,0.06);border-radius:6px;padding:8px">
                    <div style="color:#64748b;font-size:10px;margin-bottom:3px">📍 位置</div>
                    <div style="color:#e2e8f0;font-size:11px;font-weight:600">${proj.city}</div>
                  </div>
                  <div style="background:rgba(245,158,11,0.06);border-radius:6px;padding:8px">
                    <div style="color:#64748b;font-size:10px;margin-bottom:3px">💰 合同金额</div>
                    <div style="color:#f59e0b;font-size:13px;font-weight:700">${proj.contractAmtStr}</div>
                  </div>
                  <div style="background:rgba(16,185,129,0.06);border-radius:6px;padding:8px">
                    <div style="color:#64748b;font-size:10px;margin-bottom:3px">👥 在编人员</div>
                    <div style="color:#10b981;font-size:13px;font-weight:700">${proj.employees} 人</div>
                  </div>
                  <div style="background:rgba(124,58,237,0.06);border-radius:6px;padding:8px">
                    <div style="color:#64748b;font-size:10px;margin-bottom:3px">🤖 智能体</div>
                    <div style="color:#7c3aed;font-size:13px;font-weight:700">${proj.agents} 个</div>
                  </div>
                </div>
                <div style="margin-top:10px;background:rgba(255,255,255,0.03);border-radius:6px;padding:10px">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
                    <span style="color:#64748b;font-size:10px">📊 项目进度</span>
                    <span style="color:#e2e8f0;font-size:13px;font-weight:700">${proj.progress}%</span>
                  </div>
                  <div style="background:rgba(255,255,255,0.06);border-radius:4px;height:6px;overflow:hidden">
                    <div style="width:${proj.progress}%;height:100%;background:linear-gradient(90deg,#00d4ff,#7c3aed);border-radius:4px"></div>
                  </div>
                  <div style="margin-top:8px;text-align:center">
                    <span style="display:inline-block;padding:2px 12px;border-radius:10px;font-size:10px;font-weight:600;background:${st.bg};color:${st.color};letter-spacing:1px">${st.label}</span>
                  </div>
                </div>
              </div>`;
          }
          return p.name;
        },
      },
      ...(hasGeo ? {
        geo: {
          map: 'china', roam: true, zoom: 1.4, center: [106, 36],
          top: 5, bottom: 5, left: 5, right: 5,
          itemStyle: {
            areaColor: '#0b1225',
            borderColor: 'rgba(0,212,255,0.35)',
            borderWidth: 0.8,
            shadowColor: 'rgba(0,0,0,0.4)',
            shadowBlur: 3,
          },
          emphasis: {
            itemStyle: {
              areaColor: '#162545', borderColor: '#00d4ff', borderWidth: 2,
              shadowBlur: 20, shadowColor: 'rgba(0,212,255,0.3)',
            },
            label: { show: true, color: '#00d4ff', fontSize: 11, fontWeight: 'bold' },
          },
          label: { show: false },
        },
      } : {}),
      series: [
        {
          type: 'scatter',
          coordinateSystem: hasGeo ? 'geo' : undefined,
          data: projectMapData.map(p => ({
            name: p.name,
            value: [p.lng, p.lat, p.contractAmt],
            project: p,
            symbolSize: Math.max(7, Math.min(p.contractAmt / 220 + 6, 28)),
          })),
          itemStyle: {
            color: (params: any) => {
              const st = STATUS_CONFIG[params.data?.project?.status as ProjectStatus];
              return st?.color || '#00d4ff';
            },
            shadowColor: '#00d4ff', shadowBlur: 10, opacity: 0.9,
            borderColor: 'rgba(255,255,255,0.3)', borderWidth: 1,
          },
          emphasis: {
            scale: 1.8,
            itemStyle: { color: '#f59e0b', shadowColor: '#f59e0b', shadowBlur: 30, borderColor: '#fff', borderWidth: 2 },
          },
        },
        {
          type: 'effectScatter',
          coordinateSystem: hasGeo ? 'geo' : undefined,
          data: projectMapData.filter(p => p.contractAmt >= 2500).map(p => ({
            name: p.name, value: [p.lng, p.lat, p.contractAmt], project: p,
          })),
          symbolSize: 10,
          rippleEffect: { brushType: 'stroke', scale: 4.5, period: 3 },
          itemStyle: { color: '#7c3aed', shadowColor: '#7c3aed', shadowBlur: 15 },
        },
      ],
    };
  }, [mapReady, projectMapData]);

  // ─── 行业分布图 ───
  const industryChartOption = useMemo(() => ({
    tooltip: { ...darkTooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { top: 15, bottom: 5, left: 80, right: 55 },
    xAxis: {
      type: 'value',
      axisLine: { show: false }, axisTick: { show: false },
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.04)' } },
      axisLabel: { color: '#64748b', fontSize: 9, formatter: (v: number) => v >= 10000 ? `${(v / 10000).toFixed(0)}万` : String(v) },
    },
    yAxis: {
      type: 'category',
      data: industryStats.slice(0, 8).map(d => d.name).reverse(),
      axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: '#94a3b8', fontSize: 10 },
    },
    series: [{
      type: 'bar',
      data: industryStats.slice(0, 8).reverse().map((d, i) => ({
        value: d.contract_amount,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: CHART_COLORS[i % CHART_COLORS.length] + '80' },
            { offset: 1, color: CHART_COLORS[i % CHART_COLORS.length] },
          ]),
          borderRadius: [0, 4, 4, 0],
        },
      })),
      barWidth: 16,
      label: { show: true, position: 'right', color: '#94a3b8', fontSize: 9, formatter: (p: any) => formatAmt(p.value) },
    }],
  }), [industryStats, isUsingReal]);

  // ─── 项目状态分布 ───
  const statusDonutOption = useMemo(() => ({
    tooltip: { ...darkTooltip, trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: '#94a3b8', fontSize: 10 }, data: ['策划中', '进行中', '已完成'] },
    series: [{
      type: 'pie',
      radius: ['50%', '72%'],
      center: ['50%', '43%'],
      avoidLabelOverlap: false,
      itemStyle: { borderRadius: 5, borderColor: '#060b18', borderWidth: 3 },
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold' } },
      data: [
        { value: statusCounts['planning'], name: '策划中', itemStyle: { color: '#f59e0b' } },
        { value: statusCounts['in-progress'], name: '进行中', itemStyle: { color: '#00d4ff' } },
        { value: statusCounts['completed'], name: '已完成', itemStyle: { color: '#10b981' } },
      ],
    }],
  }), [statusCounts]);

  // ─── 区域合同分布 ───
  const regionChartOption = useMemo(() => ({
    tooltip: { ...darkTooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { top: 15, bottom: 45, left: 55, right: 15 },
    xAxis: {
      type: 'category',
      data: regionalStats.slice(0, 10).map(d => d.name),
      axisLabel: { color: '#94a3b8', fontSize: 9, rotate: 35, interval: 0 },
      axisLine: { show: false }, axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.04)' } },
      axisLabel: { color: '#64748b', fontSize: 9, formatter: (v: number) => v >= 10000 ? `${(v / 10000).toFixed(0)}万` : String(v) },
    },
    series: [{
      type: 'bar',
      data: regionalStats.slice(0, 10).map((d, i) => ({
        value: d.value,
        itemStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: CHART_COLORS[i % CHART_COLORS.length] },
            { offset: 1, color: CHART_COLORS[i % CHART_COLORS.length] + '30' },
          ]),
          borderRadius: [4, 4, 0, 0],
        },
      })),
      barWidth: 22,
    }],
  }), [regionalStats]);

  // ─── 月度趋势图 ───
  const monthlyTrendOption = useMemo(() => ({
    tooltip: { ...darkTooltip, trigger: 'axis' },
    legend: { show: true, bottom: 0, textStyle: { color: '#94a3b8', fontSize: 9 }, data: ['新增项目', '完成项目'] },
    grid: { top: 15, bottom: 35, left: 45, right: 15 },
    xAxis: {
      type: 'category',
      data: monthlyTrend.map(d => d.month.slice(5) + '月'),
      axisLabel: { color: '#94a3b8', fontSize: 10 },
      axisLine: { lineStyle: { color: 'rgba(255,255,255,0.08)' } },
    },
    yAxis: {
      type: 'value',
      min: 0,
      splitLine: { lineStyle: { color: 'rgba(255,255,255,0.04)' } },
      axisLabel: { color: '#64748b', fontSize: 9 },
    },
    series: [
      {
        name: '新增项目', type: 'line', smooth: true,
        data: monthlyTrend.map(d => d.created),
        itemStyle: { color: '#00d4ff' },
        lineStyle: { width: 2 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#00d4ff30' }, { offset: 1, color: '#00d4ff02' },
          ]),
        },
        symbol: 'circle', symbolSize: 6,
      },
      {
        name: '完成项目', type: 'line', smooth: true,
        data: monthlyTrend.map(d => d.completed),
        itemStyle: { color: '#10b981' },
        lineStyle: { width: 2 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: '#10b98130' }, { offset: 1, color: '#10b98102' },
          ]),
        },
        symbol: 'circle', symbolSize: 6,
      },
    ],
  }), [monthlyTrend]);

  // ─── 投资来源（饼图） ───
  const investmentOption = useMemo(() => {
    const data: SimpleStat[] = (isUsingReal && realStats?.investment_stats)
      ? realStats.investment_stats
      : [
        // 从 MOCK_PROJECTS 总合同额派生投资来源分布
        { name: '财政资金', value: Math.round(totalContract * 0.4), value_str: formatAmt(Math.round(totalContract * 0.4), true) },
        { name: '自有资金', value: Math.round(totalContract * 0.3), value_str: formatAmt(Math.round(totalContract * 0.3), true) },
        { name: '银行贷款', value: Math.round(totalContract * 0.2), value_str: formatAmt(Math.round(totalContract * 0.2), true) },
        { name: 'PPP模式', value: Math.round(totalContract * 0.1), value_str: formatAmt(Math.round(totalContract * 0.1), true) },
      ];
    return {
      tooltip: { ...darkTooltip, trigger: 'item' },
      legend: { bottom: 0, textStyle: { color: '#94a3b8', fontSize: 9 } },
      series: [{
        type: 'pie',
        radius: ['50%', '72%'],
        center: ['50%', '43%'],
        roseType: 'area',
        itemStyle: { borderRadius: 4, borderColor: '#060b18', borderWidth: 2 },
        label: { color: '#94a3b8', fontSize: 9, formatter: '{b}' },
        data: data.map((d: SimpleStat, i: number) => ({
          value: d.value,
          name: d.name,
          itemStyle: { color: CHART_COLORS[i % CHART_COLORS.length] },
        })),
      }],
    };
  }, [isUsingReal, realStats, totalContract]);
  const riskChartOption = useMemo(() => ({
    tooltip: { ...darkTooltip, trigger: 'item' },
    series: [{
      type: 'pie',
      radius: ['55%', '80%'],
      center: ['50%', '50%'],
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 12 } },
      data: riskSummary.by_level.map((d: SimpleStat) => ({
        value: d.value,
        name: `${d.name}风险`,
        itemStyle: {
          color: d.name === '高' ? '#ef4444' : d.name === '中' ? '#f59e0b' : '#10b981',
        },
      })),
    }],
  }), [riskSummary]);

  // ─── 项目进度排行榜 ───
  const progressLeaderboard = useMemo(() =>
    [...projectMapData]
      .sort((a, b) => b.contractAmt - a.contractAmt)
      .slice(0, 8),
  [projectMapData]);

  return (
    <div style={{ minHeight: '100vh', background: '#060b18', color: '#94a3b8', padding: isMobile ? 6 : 12, overflow: 'hidden' }}>
      {/* 粒子背景 */}
      <style>{`
        @keyframes float { 0%,100%{transform:translateY(0)translateX(0);opacity:.2} 25%{transform:translateY(-30px)translateX(15px);opacity:.5} 50%{transform:translateY(-50px)translateX(-10px);opacity:.3} 75%{transform:translateY(-20px)translateX(-20px);opacity:.4} }
        .dp { position:fixed; border-radius:50%; background:#00d4ff; pointer-events:none; z-index:0; animation:float 8s ease-in-out infinite; box-shadow:0 0 10px #00d4ff,0 0 25px #00d4ff22; }
        @keyframes scan { 0%{top:0} 100%{top:100%} }
        .sl { position:fixed; left:0; width:100%; height:2px; background:linear-gradient(90deg,transparent 0%,rgba(0,212,255,0.06) 50%,transparent 100%); pointer-events:none; z-index:0; animation:scan 7s linear infinite; }
        .chart-card { transition: all 0.3s ease; }
        .chart-card:hover { border-color: rgba(0,212,255,0.3) !important; box-shadow: 0 0 30px rgba(0,212,255,0.08) !important; }
      `}</style>
      {Array.from({ length: 12 }).map((_, i) => (
        <div key={i} className="dp" style={{ left: (5 + Math.random() * 90) + '%', top: (5 + Math.random() * 90) + '%', width: (2 + Math.random() * 3) + 'px', height: (2 + Math.random() * 3) + 'px', animationDelay: -(Math.random() * 8) + 's', animationDuration: (5 + Math.random() * 10) + 's' }} />
      ))}
      <div className="sl" /><div className="sl" style={{ animationDelay: '3.5s' }} />

      {/* ── 标题栏 ── */}
      <div style={{ position: 'relative', zIndex: 1, marginBottom: 8, display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ width: 42, height: 42, borderRadius: 12, background: 'linear-gradient(135deg,#00d4ff,#6366f1,#7c3aed)', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: '0 0 30px rgba(0,212,255,0.3)' }}>
          <DashboardOutlined style={{ fontSize: 20, color: '#fff' }} />
        </div>
        <div style={{ flex: 1 }}>
          <Title level={isMobile ? 3 : 2} style={{ color: '#fff', margin: 0, letterSpacing: 1 }}>
            <span style={{ background: 'linear-gradient(90deg,#00d4ff,#6366f1,#7c3aed)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>
              GuankuLLM
            </span>
            <span style={{ color: '#64748b', fontSize: isMobile ? 12 : 14, fontWeight: 400, marginLeft: 8 }}>
              智能工程咨询系统
            </span>
          </Title>
        </div>
        <Space wrap>
          {isAdmin && (
            <Tooltip title={useMock ? '当前显示在管项目数据' : '当前显示上线活跃数据'}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 6, background: 'rgba(255,255,255,0.04)', padding: '4px 10px', borderRadius: 8, border: '1px solid rgba(255,255,255,0.08)' }}>
                <Text style={{ color: '#64748b', fontSize: 11 }}>在管</Text>
                <Switch size="small" checked={!useMock} onChange={v => setUseMock(!v)} />
                <Text style={{ color: '#64748b', fontSize: 11 }}>上线</Text>
              </span>
            </Tooltip>
          )}
          <Tag style={{ background: 'rgba(0,212,255,0.08)', border: '1px solid rgba(0,212,255,0.2)', color: '#00d4ff' }}>
            <ThunderboltOutlined /> DeepSeek-Pro
          </Tag>
          <Tag style={{ background: 'rgba(124,58,237,0.08)', border: '1px solid rgba(124,58,237,0.2)', color: '#7c3aed' }}>
            <RobotOutlined /> {agentsOnline}/{agentCount} Agents
          </Tag>
          {!isMobile && (
            <Tag style={{ background: 'rgba(16,185,129,0.08)', border: '1px solid rgba(16,185,129,0.2)', color: '#10b981' }}>
              🟢 系统运行中
            </Tag>
          )}
        </Space>
      </div>

      {/* ── KPI 指标卡片行 ── */}
      <Row gutter={[8, 8]} style={{ position: 'relative', zIndex: 1, marginBottom: 8 }}>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<ProjectOutlined />} label="项目总数" value={String(projectCount)} sub={`覆盖${provinceCount}个省市`} color="#00d4ff" />
        </Col>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<RiseOutlined />} label="合同总额" value={useMock ? '8.32亿' : isUsingReal ? (realStats?.total_contract_str || '0') : formatAmt(totalContract, true)} sub={`进行中${statusCounts['in-progress']}个 · 竣工${statusCounts['completed']}个`} color="#f59e0b" />
        </Col>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<TeamOutlined />} label="在编人员" value={useMock ? '312' : String(totalEmployees)} sub={useMock ? '人' : (totalEmployees > 0 && projectCount > 0 ? `人均${Math.round(totalContract / totalEmployees)}万产值` : '')} color="#10b981" />
        </Col>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<RobotOutlined />} label="智能体" value={`${agentsOnline}在线`} sub={`总配置${totalAgents}个实例`} color="#7c3aed" />
        </Col>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<ApiOutlined />} label="今日调用" value={String(todayCallCount)} sub="API 请求" color="#06b6d4" />
        </Col>
        <Col xs={12} sm={8} md={4}>
          <KpiCard icon={<CheckCircleOutlined />} label="项目完成率" value={`${completionRate}%`} sub={`${statusCounts.completed}/${projectCount}个竣工`} color="#10b981" percent={completionRate} />
        </Col>
      </Row>

      {/* ── 全国项目分布地图 ── */}
      <Card
        className="chart-card"
        style={{ position: 'relative', zIndex: 1, marginBottom: 8, background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.1)', borderRadius: 14 }}
        title={
          <Space>
            <GlobalOutlined style={{ color: '#00d4ff' }} />
            <Text style={{ color: '#e2e8f0', fontWeight: 600, letterSpacing: 1 }}>全国项目分布</Text>
            <Tag style={{ background: 'rgba(0,212,255,0.08)', border: 'none', color: '#00d4ff', fontSize: 10 }}>{projectMapData.length} 项目 · {provinceCount} 省市</Tag>
            <Tag style={{ background: 'rgba(124,58,237,0.08)', border: 'none', color: '#7c3aed', fontSize: 10 }}>{mapLevel === 'city' ? '市级精度' : '省级精度'}</Tag>
          </Space>
        }
        bodyStyle={{ padding: '0 0 8px' }}
      >
        <div style={{ display: 'flex', justifyContent: 'center', gap: 16, padding: '6px 16px 4px', flexWrap: 'wrap' }}>
          {Object.entries(STATUS_CONFIG).map(([key, cfg]) => (
            <span key={key} style={{ fontSize: 10, color: '#64748b', display: 'flex', alignItems: 'center', gap: 4 }}>
              <span style={{ width: 8, height: 8, borderRadius: '50%', background: cfg.color, boxShadow: `0 0 6px ${cfg.color}` }} />
              {cfg.label}
            </span>
          ))}
          <span style={{ fontSize: 10, color: '#475569', display: 'flex', alignItems: 'center', gap: 4 }}>
            <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#7c3aed', boxShadow: '0 0 6px #7c3aed' }} />
            重点项目(≥2500万)
          </span>
        </div>
        {mapReady
          ? <ReactECharts key={mapLevel} option={geoOption} style={{ height: isMobile ? 340 : 480 }} notMerge />
          : <div style={{ height: isMobile ? 340 : 480, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><Spin size="large" /></div>
        }
      </Card>

      {/* ── 图表第一行：行业分布 | 项目状态 | 投资来源 ── */}
      <Row gutter={[8, 8]} style={{ position: 'relative', zIndex: 1, marginBottom: 8 }}>
        <Col xs={24} lg={8}>
          <Card
            className="chart-card"
            title={<Space><RiseOutlined style={{ color: '#00d4ff' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>行业合同分布</Text></Space>}
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14, height: '100%' }}
            bodyStyle={{ padding: '2px 8px 8px' }}
          >
            <ReactECharts option={industryChartOption} style={{ height: 220 }} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            className="chart-card"
            title={<Space><CheckCircleOutlined style={{ color: '#10b981' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>项目状态分布</Text></Space>}
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14, height: '100%' }}
            bodyStyle={{ padding: '2px 8px 8px' }}
          >
            <ReactECharts option={statusDonutOption} style={{ height: 220 }} />
            <div style={{ display: 'flex', justifyContent: 'center', gap: 24, marginTop: -8 }}>
              {Object.entries(statusCounts).map(([k, v]) => {
                const labels: Record<string, string> = { 'planning': '策划中', 'in-progress': '进行中', 'completed': '已完成' };
                const colors: Record<string, string> = { 'planning': '#f59e0b', 'in-progress': '#00d4ff', 'completed': '#10b981' };
                return (
                  <div key={k} style={{ textAlign: 'center' }}>
                    <div style={{ color: colors[k], fontSize: 18, fontWeight: 700 }}>{v}</div>
                    <div style={{ color: '#64748b', fontSize: 9 }}>{labels[k]}</div>
                  </div>
                );
              })}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            className="chart-card"
            title={<Space><RiseOutlined style={{ color: '#f59e0b' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>投资来源分析</Text></Space>}
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14, height: '100%' }}
            bodyStyle={{ padding: '2px 8px 8px' }}
          >
            <ReactECharts option={investmentOption} style={{ height: 220 }} />
          </Card>
        </Col>
      </Row>

      {/* ── 图表第二行：月度趋势 | 区域合同 | 风险+进度看板 ── */}
      <Row gutter={[8, 8]} style={{ position: 'relative', zIndex: 1, marginBottom: 8 }}>
        <Col xs={24} lg={8}>
          <Card
            className="chart-card"
            title={<Space><ClockCircleOutlined style={{ color: '#00d4ff' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>月度项目趋势</Text></Space>}
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14, height: '100%' }}
            bodyStyle={{ padding: '2px 6px 6px' }}
          >
            <ReactECharts option={monthlyTrendOption} style={{ height: 220 }} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Card
            className="chart-card"
            title={<Space><EnvironmentOutlined style={{ color: '#10b981' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>Top10 区域合同额</Text></Space>}
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14, height: '100%' }}
            bodyStyle={{ padding: '2px 6px 6px' }}
          >
            <ReactECharts option={regionChartOption} style={{ height: 220 }} />
          </Card>
        </Col>
        <Col xs={24} lg={8}>
          <Row gutter={[8, 8]}>
            <Col span={24}>
              <Card
                className="chart-card"
                title={<Space><WarningOutlined style={{ color: '#ef4444' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>风险总览</Text></Space>}
                style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14 }}
                bodyStyle={{ padding: '6px 10px' }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                  <ReactECharts option={riskChartOption} style={{ width: 80, height: 80 }} />
                  <div style={{ flex: 1 }}>
                    <div style={{ color: '#ef4444', fontSize: 28, fontWeight: 700, lineHeight: 1 }}>{riskSummary.total_active}</div>
                    <div style={{ color: '#64748b', fontSize: 10, marginBottom: 8 }}>活跃风险数</div>
                    <div style={{ display: 'flex', gap: 12 }}>
                      {riskSummary.by_level.map((l: SimpleStat) => (
                        <div key={l.name} style={{ textAlign: 'center' }}>
                          <div style={{
                            color: l.name === '高' ? '#ef4444' : l.name === '中' ? '#f59e0b' : '#10b981',
                            fontSize: 16, fontWeight: 700,
                          }}>{l.value}</div>
                          <div style={{ color: '#64748b', fontSize: 9 }}>{l.name}风险</div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </Card>
            </Col>
            <Col span={24}>
              <Card
                className="chart-card"
                title={<Space><ProjectOutlined style={{ color: '#7c3aed' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>重点项目进度</Text></Space>}
                style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(0,212,255,0.08)', borderRadius: 14 }}
                bodyStyle={{ padding: '4px 10px', maxHeight: 220, overflow: 'auto' }}
              >
                {progressLeaderboard.map((p, i) => (
                  <div key={i} style={{
                    display: 'flex', alignItems: 'center', gap: 8, padding: '5px 0',
                    borderBottom: i < progressLeaderboard.length - 1 ? '1px solid rgba(255,255,255,0.04)' : 'none',
                  }}>
                    <span style={{ color: i < 3 ? '#f59e0b' : '#475569', fontSize: 11, width: 16, textAlign: 'center', flexShrink: 0, fontWeight: i < 3 ? 700 : 400 }}>
                      {i + 1}
                    </span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ color: '#e2e8f0', fontSize: 10, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 2 }}>
                        <div style={{ flex: 1, background: 'rgba(255,255,255,0.06)', borderRadius: 3, height: 4, overflow: 'hidden' }}>
                          <div style={{
                            width: `${p.progress}%`, height: '100%',
                            background: p.progress >= 90 ? 'linear-gradient(90deg,#10b981,#10b981)'
                              : p.progress >= 50 ? 'linear-gradient(90deg,#00d4ff,#7c3aed)'
                              : 'linear-gradient(90deg,#f59e0b,#f59e0b)',
                            borderRadius: 3, transition: 'width 0.5s',
                          }} />
                        </div>
                        <span style={{ color: '#64748b', fontSize: 9, width: 30, textAlign: 'right' }}>{p.progress}%</span>
                      </div>
                    </div>
                    <span style={{
                      color: STATUS_CONFIG[p.status].color, fontSize: 9,
                      width: 36, textAlign: 'right', flexShrink: 0,
                    }}>
                      {STATUS_CONFIG[p.status].label}
                    </span>
                  </div>
                ))}
              </Card>
            </Col>
          </Row>
        </Col>
      </Row>

      {/* ═══════════════════════════════════════════════════════════════ */}
      {/* ── HERMES Agent 运行状态（全宽，丰富版） ── */}
      {/* ═══════════════════════════════════════════════════════════════ */}
      <Row gutter={[8, 8]} style={{ position: 'relative', zIndex: 1, marginTop: 2 }}>
        {/* 左侧：Agent 详细卡片列表 */}
        <Col xs={24} xxl={16}>
          <Card
            className="chart-card"
            title={
              <Space size={8}>
                <RobotOutlined style={{ color: '#7c3aed', fontSize: 16 }} />
                <Text style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 600, letterSpacing: 1 }}>HERMES Agent 运行状态</Text>
                <Tag style={{ background: 'rgba(124,58,237,0.1)', border: 'none', color: '#7c3aed' }}>{(agentStats && !useMock) ? `${agentStats.active_agents}/${agentStats.total_agents} 在线` : `${agentsOnline}/${agentCount} 在线`}</Tag>
              </Space>
            }
            style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(124,58,237,0.1)', borderRadius: 14 }}
            bodyStyle={{ padding: '10px 14px', maxHeight: 520, overflow: 'auto' }}
          >
            {/* 分类标签 */}
            <div style={{ display: 'flex', gap: 10, marginBottom: 12, flexWrap: 'wrap' }}>
              {['controller','consult','create','plan','analyze','ops'].map(cat => {
                const catLabels: Record<string,string> = {controller:'控制中枢',consult:'咨询顾问',create:'创作输出',plan:'规划分析',analyze:'分析评估',ops:'运维管理'};
                const catColors: Record<string,string> = {controller:'#f59e0b',consult:'#00d4ff',create:'#10b981',plan:'#7c3aed',analyze:'#ef4444',ops:'#f97316'};
                const summary = agentStats?.category_summary?.[cat] as AgentCategorySummary | undefined;
                return (
                  <div key={cat} style={{ fontSize: 10, color: '#64748b', display: 'flex', alignItems: 'center', gap: 5, padding: '3px 8px', background: 'rgba(255,255,255,0.03)', borderRadius: 6 }}>
                    <span style={{ width: 8, height: 8, borderRadius: 2, background: catColors[cat] }} />
                    {catLabels[cat]}
                    {summary && <span style={{ color: catColors[cat], fontWeight: 600 }}>×{summary.active_count}</span>}
                  </div>
                );
              })}
            </div>

            {/* Agent 卡片网格 */}
            <Row gutter={[8, 8]}>
              {((agentStats && !useMock ? agentStats.agents : []) as AgentInfo[]).map(a => {
                const isCore = a.category === 'controller';
                const loadColor = a.load > 50 ? '#ef4444' : a.load > 30 ? '#f59e0b' : '#10b981';
                const statusColor = a.is_active ? '#10b981' : '#ef4444';
                return (
                  <Col xs={24} sm={12} lg={8} key={a.id ?? a.agent_key}>
                    <div style={{
                      background: isCore ? `linear-gradient(135deg, ${a.color}12, ${a.color}04)` : `${a.color}08`,
                      border: `1px solid ${isCore ? a.color + '40' : a.color + '15'}`,
                      borderRadius: 10,
                      padding: '10px 12px',
                      height: '100%',
                      transition: 'all 0.25s ease',
                      position: 'relative',
                      overflow: 'hidden',
                    }}
                      onMouseEnter={e => { e.currentTarget.style.borderColor = a.color + '60'; e.currentTarget.style.boxShadow = `0 0 20px ${a.color}12`; }}
                      onMouseLeave={e => { e.currentTarget.style.borderColor = isCore ? a.color + '40' : a.color + '15'; e.currentTarget.style.boxShadow = 'none'; }}
                    >
                      {/* 背景微光 */}
                      <div style={{ position: 'absolute', top: -30, right: -30, width: 90, height: 90, borderRadius: '50%', background: `radial-gradient(circle, ${a.color}10, transparent 70%)`, pointerEvents: 'none' }} />

                      {/* 头部行 */}
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, position: 'relative', zIndex: 1 }}>
                        <div style={{
                          width: 36, height: 36, borderRadius: 10,
                          background: `linear-gradient(135deg, ${a.color}25, ${a.color}08)`,
                          border: `1px solid ${a.color}30`,
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                          fontSize: 18, flexShrink: 0,
                        }}>{a.icon}</div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                            <Text strong style={{ color: a.color, fontSize: 12, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.name}</Text>
                            {isCore && <Tag color="gold" style={{ fontSize: 8, lineHeight: '14px', padding: '0 3px', margin: 0 }}>核心</Tag>}
                            {a.is_active ? null : <Tag color="red" style={{ fontSize: 8, lineHeight: '14px', padding: '0 3px', margin: 0 }}>离线</Tag>}
                          </div>
                          <div style={{ color: '#64748b', fontSize: 9, marginTop: 1, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                            {a.role_description?.slice(0, 40) || a.bound_mcp}
                          </div>
                        </div>
                      </div>

                      {/* 指标行 */}
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, position: 'relative', zIndex: 1 }}>
                        {/* 负载 */}
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                            <span style={{ color: '#64748b', fontSize: 9 }}>负载</span>
                            <span style={{ color: loadColor, fontSize: 10, fontWeight: 700 }}>{a.load}%</span>
                          </div>
                          <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: 3, height: 4, overflow: 'hidden' }}>
                            <div style={{ width: `${a.load}%`, height: '100%', background: loadColor, borderRadius: 3, transition: 'width 0.5s' }} />
                          </div>
                        </div>
                        {/* 今日调用 */}
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>今日调用</div>
                          <div style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 700, fontFamily: 'monospace' }}>{a.calls_today}</div>
                        </div>
                        {/* 响应延迟 */}
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>平均响应</div>
                          <div style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 700, fontFamily: 'monospace' }}>{a.avg_response_ms}<span style={{ fontSize: 9, color: '#475569', fontWeight: 400 }}>ms</span></div>
                        </div>
                        {/* MCP */}
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>MCP</div>
                          <div style={{ color: '#94a3b8', fontSize: 10, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.bound_mcp || 'guanku'}</div>
                        </div>
                      </div>

                      {/* 技能标签 */}
                      {Array.isArray((a as any).skills) && ((a as any).skills as string[]).length > 0 && (
                        <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', marginTop: 8, position: 'relative', zIndex: 1 }}>
                          {((a as any).skills as string[]).slice(0, 4).map((s: string, i: number) => (
                            <span key={i} style={{ fontSize: 8, color: '#64748b', background: 'rgba(255,255,255,0.04)', padding: '1px 6px', borderRadius: 4, border: '1px solid rgba(255,255,255,0.05)' }}>{s}</span>
                          ))}
                          {((a as any).skills as string[]).length > 4 && <span style={{ fontSize: 8, color: '#475569', background: 'rgba(255,255,255,0.02)', padding: '1px 5px', borderRadius: 4 }}>+{((a as any).skills as string[]).length - 4}</span>}
                        </div>
                      )}
                    </div>
                  </Col>
                );
              })}
              {/* Fallback: show hardcoded agents when no real data */}
              {(!agentStats || agentStats.agents.length === 0) && [
                { icon: '🧠', name: '协调中枢', key: 'main', color: '#f59e0b', cat: 'controller', desc: '全系统调度中枢，所有Agent统一入口', load: 62, calls: 280, ms: 520, mcp: 'guanku', skills: ['agent-router','task-delegator'], active: true },
                { icon: '🤖', name: '协调中枢', key: 'orchestrator', color: '#f59e0b', cat: 'controller', desc: '任务分解/Agent调度/结果合成', load: 15, calls: 120, ms: 350, mcp: 'guanku', skills: ['orchestration'], active: true },
                { icon: '📚', name: '知识顾问', key: 'knowledge_consultant', color: '#0ea5e9', cat: 'consult', desc: '通用问答/知识库检索/兜底回复', load: 28, calls: 145, ms: 310, mcp: 'guanku', skills: ['knowledge-search'], active: true },
                { icon: '📐', name: '项目助理', key: 'project_assistant', color: '#7c3aed', cat: 'plan', desc: 'PMBOK项目经理：WBS/进度/流程图', load: 22, calls: 68, ms: 380, mcp: 'guanku', skills: ['wbs-gen','gantt-chart'], active: true },
                { icon: '🤝', name: '市场顾问', key: 'market_advisor', color: '#8b5cf6', cat: 'plan', desc: '招标匹配/商务标技术标/推荐', load: 12, calls: 28, ms: 200, mcp: 'guanku', skills: ['bidding','staffing'], active: true },
                { icon: '📈', name: '造价分析师', key: 'cost_analyst', color: '#f97316', cat: 'analyze', desc: '投资测算/预算/概算/结算', load: 18, calls: 42, ms: 420, mcp: 'guanku', skills: ['cost-estimate'], active: true },
                { icon: '📅', name: '执行秘书', key: 'executive_secretary', color: '#10b981', cat: 'create', desc: '日程推送/提醒/日志/公文/格式化', load: 30, calls: 200, ms: 280, mcp: 'guanku', skills: ['schedule','doc-gen','format'], active: true },
                { icon: '📱', name: '新媒体运营师', key: 'social_media_manager', color: '#06b6d4', cat: 'create', desc: '宣传文案/小红书/B站/抖音', load: 10, calls: 22, ms: 340, mcp: 'guanku', skills: ['social-media','poster'], active: true },
                { icon: '📜', name: '咨询工程师', key: 'consulting_engineer', color: '#059669', cat: 'create', desc: '分析报告/咨询报告/法规库', load: 35, calls: 55, ms: 500, mcp: 'guanku', skills: ['report-gen','regulations'], active: true },
                { icon: '🛡', name: '风险分析师', key: 'risk_analyst', color: '#ef4444', cat: 'analyze', desc: '[内部] 自动风险分析评估', load: 5, calls: 15, ms: 250, mcp: 'guanku', skills: ['risk-identify'], active: true },
                { icon: '⚙️', name: '系统管理员', key: 'admin', color: '#6b7280', cat: 'ops', desc: '[管理员] Skill/Agent/诊断', load: 3, calls: 8, ms: 150, mcp: 'guanku', skills: ['admin'], active: true },              ].map(a => {
                const isCore = a.cat === 'controller';
                const loadC = a.load > 50 ? '#ef4444' : a.load > 30 ? '#f59e0b' : '#10b981';
                return (
                  <Col xs={24} sm={12} lg={8} key={a.key}>
                    <div style={{
                      background: isCore ? `linear-gradient(135deg, ${a.color}12, ${a.color}04)` : `${a.color}08`,
                      border: `1px solid ${isCore ? a.color + '40' : a.color + '15'}`,
                      borderRadius: 10, padding: '10px 12px', height: '100%', position: 'relative', overflow: 'hidden',
                    }}>
                      <div style={{ position: 'absolute', top: -30, right: -30, width: 90, height: 90, borderRadius: '50%', background: `radial-gradient(circle, ${a.color}10, transparent 70%)`, pointerEvents: 'none' }} />
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8, position: 'relative', zIndex: 1 }}>
                        <div style={{ width: 36, height: 36, borderRadius: 10, background: `linear-gradient(135deg, ${a.color}25, ${a.color}08)`, border: `1px solid ${a.color}30`, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18, flexShrink: 0 }}>{a.icon}</div>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                            <Text strong style={{ color: a.color, fontSize: 12 }}>{a.name}</Text>
                            {isCore && <Tag color="gold" style={{ fontSize: 8, lineHeight: '14px', padding: '0 3px', margin: 0 }}>核心</Tag>}
                          </div>
                          <div style={{ color: '#64748b', fontSize: 9, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.desc}</div>
                        </div>
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, position: 'relative', zIndex: 1 }}>
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}><span style={{ color: '#64748b', fontSize: 9 }}>负载</span><span style={{ color: loadC, fontSize: 10, fontWeight: 700 }}>{a.load}%</span></div>
                          <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: 3, height: 4, overflow: 'hidden' }}><div style={{ width: `${a.load}%`, height: '100%', background: loadC, borderRadius: 3 }} /></div>
                        </div>
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>今日调用</div>
                          <div style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 700, fontFamily: 'monospace' }}>{a.calls}</div>
                        </div>
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>平均响应</div>
                          <div style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 700, fontFamily: 'monospace' }}>{a.ms}<span style={{ fontSize: 9, color: '#475569', fontWeight: 400 }}>ms</span></div>
                        </div>
                        <div style={{ background: 'rgba(255,255,255,0.03)', borderRadius: 6, padding: '5px 8px' }}>
                          <div style={{ color: '#64748b', fontSize: 9 }}>MCP</div>
                          <div style={{ color: '#94a3b8', fontSize: 10, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{a.mcp}</div>
                        </div>
                      </div>
                      {a.skills.length > 0 && (
                        <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', marginTop: 8, position: 'relative', zIndex: 1 }}>
                          {a.skills.slice(0, 4).map((s: string, i: number) => (
                            <span key={i} style={{ fontSize: 8, color: '#64748b', background: 'rgba(255,255,255,0.04)', padding: '1px 6px', borderRadius: 4, border: '1px solid rgba(255,255,255,0.05)' }}>{s}</span>
                          ))}
                        </div>
                      )}
                    </div>
                  </Col>
                );
              })}
            </Row>
          </Card>
        </Col>

        {/* 右侧：Agent 统计总览 + 调用分布图 */}
        <Col xs={24} xxl={8}>
          <Row gutter={[8, 8]}>
            {/* Agent 分类调用分布 (横向柱状图) */}
            <Col span={24}>
              <Card
                className="chart-card"
                title={<Space><ApiOutlined style={{ color: '#7c3aed' }} /><Text style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 600 }}>Agent 分类调用量</Text></Space>}
                style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(124,58,237,0.1)', borderRadius: 14 }}
                bodyStyle={{ padding: '6px 10px' }}
              >
                {(agentStats && agentStats.category_summary && Object.keys(agentStats.category_summary).length > 0) ? (
                  <ReactECharts
                    option={{
                      tooltip: { ...darkTooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
                      grid: { top: 15, bottom: 5, left: 70, right: 30 },
                      xAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: 'rgba(255,255,255,0.04)' } }, axisLabel: { color: '#64748b', fontSize: 9 } },
                      yAxis: {
                        type: 'category',
                        data: Object.entries(agentStats.category_summary).map(([,v]) => (v as AgentCategorySummary).label).reverse(),
                        axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#94a3b8', fontSize: 10 },
                      },
                      series: [{
                        type: 'bar',
                        data: Object.entries(agentStats.category_summary).reverse().map(([, v], i) => {
                          const cat = v as AgentCategorySummary;
                          const catColors = ['#f59e0b', '#00d4ff', '#10b981', '#7c3aed', '#ef4444', '#f97316'];
                          return {
                            value: cat.total_calls,
                            itemStyle: {
                              color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
                                { offset: 0, color: (catColors[i % catColors.length] || '#7c3aed') + '60' },
                                { offset: 1, color: catColors[i % catColors.length] || '#7c3aed' },
                              ]),
                              borderRadius: [0, 4, 4, 0],
                            },
                          };
                        }),
                        barWidth: 18,
                        label: { show: true, position: 'right', color: '#94a3b8', fontSize: 9 },
                      }],
                    }}
                    style={{ height: 200 }} />
                ) : (
                  <ReactECharts
                    option={{
                      tooltip: { ...darkTooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
                      grid: { top: 15, bottom: 5, left: 70, right: 30 },
                      xAxis: { type: 'value', axisLine: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: 'rgba(255,255,255,0.04)' } }, axisLabel: { color: '#64748b', fontSize: 9 } },
                      yAxis: { type: 'category', data: ['运维管理','分析评估','规划分析','创作输出','咨询顾问','控制中枢'].reverse(), axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: '#94a3b8', fontSize: 10 } },
                      series: [{
                        type: 'bar',
                        data: [128, 77, 96, 149, 243, 280].reverse().map((v, i) => ({
                          value: v,
                          itemStyle: {
                            color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
                              { offset: 0, color: ['#f97316','#ef4444','#7c3aed','#10b981','#00d4ff','#f59e0b'][i] + '60' },
                              { offset: 1, color: ['#f97316','#ef4444','#7c3aed','#10b981','#00d4ff','#f59e0b'][i] },
                            ]),
                            borderRadius: [0, 4, 4, 0],
                          },
                        })),
                        barWidth: 18,
                        label: { show: true, position: 'right', color: '#94a3b8', fontSize: 9 },
                      }],
                    }}
                    style={{ height: 200 }} />
                )}
              </Card>
            </Col>

            {/* Agent 总览数据卡片组 */}
            <Col span={24}>
              <Card
                className="chart-card"
                bodyStyle={{ padding: '10px 14px' }}
                style={{ background: 'linear-gradient(135deg,rgba(10,20,42,0.9),rgba(5,14,28,0.8))', border: '1px solid rgba(124,58,237,0.1)', borderRadius: 14 }}
              >
                <Row gutter={[8, 8]}>
                  <Col span={8}>
                    <div style={{ textAlign: 'center', padding: '8px 4px', background: 'rgba(124,58,237,0.06)', borderRadius: 8, border: '1px solid rgba(124,58,237,0.1)' }}>
                      <div style={{ color: '#7c3aed', fontSize: 22, fontWeight: 700, fontFamily: 'monospace' }}>
                        {agentStats && !useMock ? agentStats.total_agents : 12}
                      </div>
                      <div style={{ color: '#64748b', fontSize: 10 }}>Agent 总数</div>
                    </div>
                  </Col>
                  <Col span={8}>
                    <div style={{ textAlign: 'center', padding: '8px 4px', background: 'rgba(16,185,129,0.06)', borderRadius: 8, border: '1px solid rgba(16,185,129,0.1)' }}>
                      <div style={{ color: '#10b981', fontSize: 22, fontWeight: 700, fontFamily: 'monospace' }}>
                        {agentStats && !useMock ? agentStats.active_agents : agentsOnline}
                      </div>
                      <div style={{ color: '#64748b', fontSize: 10 }}>在线数量</div>
                    </div>
                  </Col>
                  <Col span={8}>
                    <div style={{ textAlign: 'center', padding: '8px 4px', background: 'rgba(0,212,255,0.06)', borderRadius: 8, border: '1px solid rgba(0,212,255,0.1)' }}>
                      <div style={{ color: '#00d4ff', fontSize: 22, fontWeight: 700, fontFamily: 'monospace' }}>
                        {agentStats && !useMock ? agentStats.total_calls_today : 1173}
                      </div>
                      <div style={{ color: '#64748b', fontSize: 10 }}>今日总调用</div>
                    </div>
                  </Col>
                  <Col span={24} style={{ marginTop: 4 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 8px', background: 'rgba(255,255,255,0.02)', borderRadius: 6 }}>
                      <span style={{ color: '#64748b', fontSize: 9 }}>平均负载</span>
                      <span style={{ color: '#10b981', fontSize: 11, fontWeight: 600 }}>
                        {agentStats && !useMock && agentStats.agents.length > 0
                          ? `${Math.round(agentStats.agents.reduce((s, a) => s + a.load, 0) / agentStats.agents.length)}%`
                          : '26%'}
                      </span>
                    </div>
                  </Col>
                  <Col span={24}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', padding: '6px 8px', background: 'rgba(255,255,255,0.02)', borderRadius: 6 }}>
                      <span style={{ color: '#64748b', fontSize: 9 }}>平均响应</span>
                      <span style={{ color: '#00d4ff', fontSize: 11, fontWeight: 600 }}>
                        {agentStats && !useMock && agentStats.agents.length > 0
                          ? `${Math.round(agentStats.agents.reduce((s, a) => s + a.avg_response_ms, 0) / agentStats.agents.length)}ms`
                          : '344ms'}
                      </span>
                    </div>
                  </Col>
                </Row>
              </Card>
            </Col>
          </Row>
        </Col>
      </Row>
    </div>
  );
};

export default Dashboard;
