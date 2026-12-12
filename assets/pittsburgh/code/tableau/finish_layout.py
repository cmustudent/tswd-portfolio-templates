from pathlib import Path
import xml.etree.ElementTree as E
p=Path(__file__).resolve().parent/'Pittsburgh_Air_Quality_Midterm.twb'
t=E.parse(p);r=t.getroot();zones=r.find('./dashboards/dashboard/zones')
positions={'3':(0,18000,56000,35000),'4':(56000,18000,44000,35000),'5':(0,53000,50000,37000),'6':(50000,53000,50000,37000),'8':(0,11000,100000,7000),'7':(0,91000,100000,9000)}
for z in zones:
    if z.get('id') in positions:
        x,y,w,h=positions[z.get('id')]
        for k,v in zip(['x','y','w','h'],[x,y,w,h]):z.set(k,str(v))
    if z.get('id')=='2':z.find('.//run').text='EPA daily PM2.5 · Allegheny County · Click a bubble to filter stations; click empty plot space to reset'
    if z.get('id')=='7':z.find('.//run').text='EPA AQS 88101 · Prior = Jun 16–24; episode = Jun 25–Jul 3, 2023. Full episode dataset: 53/54 station-days.\nBlank heatmap cell = unavailable. Descriptive monitor comparisons; neighborhood exposure and causes are not estimated.'
E.indent(r);t.write(p,encoding='utf-8',xml_declaration=True)
print(p)
