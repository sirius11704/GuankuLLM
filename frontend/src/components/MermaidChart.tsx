import React, { useEffect, useRef } from 'react';
import mermaid from 'mermaid';
import { Button, Tooltip, message } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';

interface MermaidChartProps {
  chart: string;
}

const MermaidChart: React.FC<MermaidChartProps> = ({ chart }) => {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    mermaid.initialize({
      startOnLoad: true,
      theme: 'default',
      securityLevel: 'loose',
      flowchart: { htmlLabels: false }
    });
  }, []);

  useEffect(() => {
    if (ref.current && chart) {
      // Reset content
      ref.current.innerHTML = '';
      
      // Create a unique ID for the chart
      const id = `mermaid-${Math.random().toString(36).substr(2, 9)}`;
      
      try {
        mermaid.render(id, chart).then(({ svg }) => {
          if (ref.current) {
            ref.current.innerHTML = svg;
          }
        });
      } catch (error) {
        console.error('Mermaid rendering failed:', error);
        if (ref.current) {
            ref.current.innerHTML = '<div style="color:red">Failed to render diagram</div>';
        }
      }
    }
  }, [chart]);

  const handleDownload = () => {
      if (!ref.current) return;
      const svg = ref.current.querySelector('svg');
      if (!svg) return;

      // Get dimensions
      const box = svg.getBoundingClientRect();
      const width = box.width;
      const height = box.height;

      // Clone the SVG to avoid modifying the visible one (optional, but good for safety)
      // and ensure it has width/height attributes
      const svgClone = svg.cloneNode(true) as SVGSVGElement;
      svgClone.setAttribute('width', `${width}`);
      svgClone.setAttribute('height', `${height}`);
      
      // Serialize
      const svgData = new XMLSerializer().serializeToString(svgClone);
      // Use Base64 encoding to avoid tainting the canvas
      const base64Data = btoa(unescape(encodeURIComponent(svgData)));
      const imgSource = `data:image/svg+xml;base64,${base64Data}`;
      
      // Create Canvas
      const canvas = document.createElement('canvas');
      canvas.width = width * 2; // 2x scale for better resolution
      canvas.height = height * 2;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      
      // Scale context
      ctx.scale(2, 2);

      // Create Image
      const img = new Image();
      img.crossOrigin = 'anonymous';
      
      img.onload = () => {
          // Fill white background (Mermaid is transparent by default)
          ctx.fillStyle = 'white';
          ctx.fillRect(0, 0, width, height);
          
          ctx.drawImage(img, 0, 0, width, height);
          
          try {
              const pngUrl = canvas.toDataURL('image/png');
              const downloadLink = document.createElement('a');
              downloadLink.href = pngUrl;
              downloadLink.download = `flowchart-${new Date().getTime()}.png`;
              document.body.appendChild(downloadLink);
              downloadLink.click();
              document.body.removeChild(downloadLink);
          } catch (e) {
              console.error("Canvas export failed", e);
              message.error("无法下载图片：浏览器安全限制 (Tainted Canvas)");
          }
      };
      
      img.src = imgSource;
  };

  return (
    <div style={{ position: 'relative' }}>
        <div style={{ position: 'absolute', top: 0, right: 0, zIndex: 10 }}>
            <Tooltip title="下载为图片">
                <Button 
                    type="text" 
                    icon={<DownloadOutlined />} 
                    onClick={handleDownload}
                />
            </Tooltip>
        </div>
        <div ref={ref} className="mermaid-chart" style={{ overflowX: 'auto', padding: '20px 0' }} />
    </div>
  );
};

export default MermaidChart;
