import React, { useState, useMemo } from 'react';
import { Tooltip, Button, Space, Radio } from 'antd';
import { ZoomInOutlined, ZoomOutOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import quarterOfYear from 'dayjs/plugin/quarterOfYear';
dayjs.extend(quarterOfYear);

export interface GanttTaskItem {
  id: string;
  name: string;
  start: Date;
  end: Date;
  actualStart?: Date;
  actualEnd?: Date;
  progress: number;
}

interface SimpleGanttProps {
  tasks: GanttTaskItem[];
  onTaskClick?: (taskId: string) => void;
}

type ViewMode = 'Day' | 'Month' | 'Quarter' | 'Year';

const CustomGantt: React.FC<SimpleGanttProps> = ({ tasks, onTaskClick }) => {
  const [viewMode, setViewMode] = useState<ViewMode>('Day');

  if (!tasks || tasks.length === 0) {
    return <div>暂无任务数据</div>;
  }

  // Determine Timeline Range
  const minDate = useMemo(() => {
      const dates = tasks.flatMap(t => {
          const d = [t.start];
          if (t.actualStart) d.push(t.actualStart);
          return d;
      });
      const d = new Date(Math.min(...dates.map(t => t.getTime())));
      d.setDate(d.getDate() - 7); // Buffer
      return d;
  }, [tasks]);

  const maxDate = useMemo(() => {
      const dates = tasks.flatMap(t => {
          const d = [t.end];
          if (t.actualEnd) d.push(t.actualEnd);
          return d;
      });
      const d = new Date(Math.max(...dates.map(t => t.getTime())));
      d.setDate(d.getDate() + 30); // Buffer
      return d;
  }, [tasks]);

  // View Mode Settings
  const getSettings = (mode: ViewMode) => {
      switch (mode) {
          case 'Day': return { colWidth: 40, unit: 'day' };
          case 'Month': return { colWidth: 100, unit: 'month' };
          case 'Quarter': return { colWidth: 150, unit: 'quarter' };
          case 'Year': return { colWidth: 200, unit: 'year' };
      }
  };
  const { colWidth } = getSettings(viewMode);
  const headerHeight = 40;
  const rowHeight = 40;

  // Generate Headers
  const headers = useMemo(() => {
      const heads = [];
      const curr = dayjs(minDate);
      const end = dayjs(maxDate);
      
      let iter = curr;
      if (viewMode === 'Day') {
          // Align to start of day? Already done via minDate logic usually.
          while (iter.isBefore(end)) {
              heads.push({ 
                  label: iter.format('D'), 
                  subLabel: iter.format('M月'),
                  date: iter.toDate(),
                  width: colWidth 
              });
              iter = iter.add(1, 'day');
          }
      } else if (viewMode === 'Month') {
          iter = iter.startOf('month');
          while (iter.isBefore(end)) {
              heads.push({ 
                  label: iter.format('YYYY-MM'), 
                  date: iter.toDate(),
                  width: colWidth 
              });
              iter = iter.add(1, 'month');
          }
      } else if (viewMode === 'Quarter') {
          iter = iter.startOf('quarter');
          while (iter.isBefore(end)) {
              heads.push({ 
                  label: `${iter.format('YYYY')} Q${iter.quarter()}`, 
                  date: iter.toDate(),
                  width: colWidth 
              });
              iter = iter.add(1, 'quarter');
          }
      } else if (viewMode === 'Year') {
          iter = iter.startOf('year');
          while (iter.isBefore(end)) {
              heads.push({ 
                  label: iter.format('YYYY'), 
                  date: iter.toDate(),
                  width: colWidth 
              });
              iter = iter.add(1, 'year');
          }
      }
      return heads;
  }, [minDate, maxDate, viewMode, colWidth]);

  // Calculate Position
  const getPos = (date: Date) => {
      const d = dayjs(date);
      const start = dayjs(minDate);
      let diff = 0;
      
      if (viewMode === 'Day') {
          diff = d.diff(start, 'day', true);
      } else if (viewMode === 'Month') {
          diff = d.diff(start, 'month', true);
      } else if (viewMode === 'Quarter') {
          diff = d.diff(start, 'month', true) / 3;
      } else if (viewMode === 'Year') {
          diff = d.diff(start, 'year', true);
      }
      return diff * colWidth;
  };

  const handleZoomIn = () => {
      if (viewMode === 'Year') setViewMode('Quarter');
      else if (viewMode === 'Quarter') setViewMode('Month');
      else if (viewMode === 'Month') setViewMode('Day');
  };

  const handleZoomOut = () => {
      if (viewMode === 'Day') setViewMode('Month');
      else if (viewMode === 'Month') setViewMode('Quarter');
      else if (viewMode === 'Quarter') setViewMode('Year');
  };

  return (
    <div id="gantt-container" style={{ position: 'relative' }}>
        <div style={{ marginBottom: 8, display: 'flex', justifyContent: 'flex-end', alignItems: 'center' }}>
            <Space>
                <Radio.Group value={viewMode} onChange={e => setViewMode(e.target.value)} size="small">
                    <Radio.Button value="Day">日</Radio.Button>
                    <Radio.Button value="Month">月</Radio.Button>
                    <Radio.Button value="Quarter">季</Radio.Button>
                    <Radio.Button value="Year">年</Radio.Button>
                </Radio.Group>
                <Button icon={<ZoomInOutlined />} onClick={handleZoomIn} disabled={viewMode === 'Day'} size="small" />
                <Button icon={<ZoomOutOutlined />} onClick={handleZoomOut} disabled={viewMode === 'Year'} size="small" />
            </Space>
        </div>
        
        <div style={{ overflowX: 'auto', border: '1px solid #f0f0f0', borderRadius: 4, maxHeight: 600 }}>
        <div style={{ display: 'flex', minWidth: headers.length * colWidth + 200 }}>
            {/* Task List Column */}
            <div style={{ 
                width: 200, 
                position: 'sticky', 
                left: 0, 
                zIndex: 10, 
                background: '#fff', 
                borderRight: '1px solid #f0f0f0',
                boxShadow: '2px 0 5px rgba(0,0,0,0.05)'
            }}>
                <div style={{ 
                    height: headerHeight, 
                    borderBottom: '1px solid #f0f0f0', 
                    padding: '0 16px', 
                    lineHeight: `${headerHeight}px`,
                    fontWeight: 'bold',
                    background: '#fafafa'
                }}>
                    任务名称
                </div>
                {tasks.map(task => (
                    <Tooltip key={task.id} title={task.name}>
                        <div onClick={() => onTaskClick && onTaskClick(task.id)} style={{ 
                            height: rowHeight, 
                            borderBottom: '1px solid #f0f0f0', 
                            padding: '0 16px', 
                            lineHeight: `${rowHeight}px`,
                            whiteSpace: 'nowrap',
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            cursor: 'pointer',
                            backgroundColor: task.progress === 100 ? '#f6ffed' : '#fff'
                        }}>
                            {task.progress === 100 ? '✅ ' : '⬜ '}{task.name}
                        </div>
                    </Tooltip>
                ))}
            </div>

            {/* Timeline Column */}
            <div style={{ flex: 1, position: 'relative' }}>
                {/* Header */}
                <div style={{ 
                    height: headerHeight, 
                    borderBottom: '1px solid #f0f0f0', 
                    background: '#fafafa',
                    position: 'relative',
                    whiteSpace: 'nowrap'
                }}>
                    {headers.map((h, i) => (
                        <div key={i} style={{ 
                            display: 'inline-block',
                            width: h.width, 
                            textAlign: 'center', 
                            fontSize: 12,
                            borderRight: '1px solid #e8e8e8',
                            height: '100%',
                            lineHeight: `${headerHeight}px`,
                            overflow: 'hidden',
                            boxSizing: 'border-box'
                        }}>
                            {h.label}
                        </div>
                    ))}
                </div>

                {/* Grid & Bars */}
                <div style={{ position: 'relative', height: tasks.length * rowHeight }}>
                    {/* Grid Lines */}
                    {headers.map((h, i) => (
                        <div key={i} style={{ 
                            position: 'absolute', 
                            left: i * colWidth, 
                            top: 0, 
                            bottom: 0, 
                            borderRight: '1px solid #f5f5f5',
                            width: colWidth,
                            boxSizing: 'border-box'
                        }} />
                    ))}

                    {/* Bars */}
                    {tasks.map((task) => {
                        const planLeft = getPos(task.start);
                        const planWidth = Math.max(getPos(task.end) - planLeft, 5);
                        
                        let actualBar = null;
                        if (task.actualStart && task.actualEnd) {
                            const actualLeft = getPos(task.actualStart);
                            const actualWidth = Math.max(getPos(task.actualEnd) - actualLeft, 5);
                            
                            // Check for delay or early
                            let delayBar = null;
                            let barColor = '#52c41a'; // Default Green (On Time/Early)

                            if (task.actualEnd > task.end) {
                                barColor = '#bfbfbf'; // Gray for the "on time" part if there is delay? Or keep main part gray and delay red?
                                // User said: "Show green or red based on adjustment"
                                // Let's interpret: If adjusted time > plan time -> RED (or part red)
                                // If adjusted time <= plan time -> GREEN
                                
                                // Actually, if we have delay, the "main" bar (up to plan end) can be gray/green, and the overflow is red.
                                // But simpler visualization:
                                // If Actual End <= Plan End: Whole Actual Bar is Green.
                                // If Actual End > Plan End: Actual Bar part overlapping plan is Green (or Gray), Overflow is Red.
                                
                                // Let's try:
                                // Main Actual Bar is Green.
                                // If delay, we add a Red bar at the end.
                                // Wait, if delay, the "Actual Bar" (gray/green) goes up to Actual End.
                                // We should split it.
                                
                                // Revised Logic:
                                // Base Actual Bar: From Actual Start to Actual End.
                                // Color: Green.
                                // If Actual End > Plan End:
                                //   The part from Plan End to Actual End should be Red.
                                //   The part from Actual Start to Plan End should be Green.
                                
                                // Let's calculate:
                                const delayStart = task.end > task.actualStart ? task.end : task.actualStart;
                                const delayLeft = getPos(delayStart);
                                const delayWidth = Math.max(getPos(task.actualEnd) - delayLeft, 0);
                                
                                if (delayWidth > 0) {
                                    delayBar = (
                                        <div style={{
                                            position: 'absolute',
                                            left: delayLeft - actualLeft,
                                            width: delayWidth,
                                            top: 0,
                                            height: '100%',
                                            background: '#ff4d4f', // Red
                                            borderRadius: '0 4px 4px 0',
                                            zIndex: 2
                                        }} />
                                    );
                                    // The main bar underneath will be the background color.
                                    // To show "Green" for the good part, we can set main bar to Green.
                                    // But if delayBar covers the end, it works.
                                }
                                barColor = '#52c41a'; // Green base
                            } else {
                                // Early or On Time
                                barColor = '#52c41a'; // Green
                            }
                            
                            actualBar = (
                                <div style={{
                                    position: 'absolute',
                                    left: actualLeft,
                                    width: actualWidth,
                                    top: 22,
                                    height: 12,
                                    background: barColor, 
                                    borderRadius: 4,
                                    opacity: 0.8,
                                    overflow: 'hidden' // To clip the red bar if needed? No, red bar is child.
                                }}>
                                    {delayBar}
                                </div>
                            );
                        }

                        return (
                            <div key={task.id} style={{ 
                                height: rowHeight, 
                                position: 'relative', 
                                borderBottom: '1px solid #f5f5f5' 
                            }}>
                                <Tooltip title={
                                    <div>
                                        <div>{task.name}</div>
                                        <div>计划: {dayjs(task.start).format('YYYY-MM-DD')} ~ {dayjs(task.end).format('YYYY-MM-DD')}</div>
                                        {task.actualStart && task.actualEnd && (
                                            <div>实际: {dayjs(task.actualStart).format('YYYY-MM-DD')} ~ {dayjs(task.actualEnd).format('YYYY-MM-DD')}</div>
                                        )}
                                        <div>进度: {task.progress}%</div>
                                    </div>
                                }>
                                    {/* Plan Bar (Blue) */}
                                    <div 
                                        onClick={() => onTaskClick && onTaskClick(task.id)}
                                        style={{
                                            position: 'absolute',
                                            left: planLeft,
                                            width: planWidth,
                                            top: 6,
                                            height: 12,
                                            background: '#1890ff',
                                            borderRadius: 4,
                                            cursor: 'pointer',
                                            opacity: 0.8
                                        }}
                                    >
                                        <div style={{ 
                                            width: `${task.progress}%`, 
                                            background: 'rgba(255,255,255,0.3)', 
                                            height: '100%',
                                            borderRadius: 4 
                                        }} />
                                    </div>
                                    
                                    {/* Actual Bar (Gray) */}
                                    {actualBar}
                                </Tooltip>
                            </div>
                        );
                    })}
                </div>
            </div>
        </div>
        </div>
    </div>
  );
};

export default CustomGantt;
