from pathlib import Path
import xml.etree.ElementTree as E
import zipfile

ROOT=Path(__file__).resolve().parent
path=ROOT/'Pittsburgh_Air_Quality_Midterm.twb'
tree=E.parse(path);r=tree.getroot()
for v in r.findall("./windows/window[@class='dashboard']/viewpoints/viewpoint"):
    z=v.find('zoom')
    if z is None:z=E.SubElement(v,'zoom')
    z.set('type','entire-view')
titles={
 '02 Station day heatmap':'Station × day | Daily PM2.5 (µg/m³)',
 '03 Baseline to episode':'Prior nine days → episode | Mean PM2.5',
 '04 Peak and coverage':'Baseline mean vs episode peak (µg/m³)'
}
for s in r.findall('./worksheets/worksheet'):
    name=s.get('name')
    if name in titles:s.find('./layout-options/title/formatted-text/run').text=titles[name]
    if name=='02 Station day heatmap':
        s.find(".//style-rule[@element='mark']/format[@attr='mark-labels-show']").set('value','true')
    # Source values remain available in native hover tooltips.
actions=r.find('actions')
if actions is not None:
    for a in actions:
        a.find('source').set('worksheet','04 Peak and coverage')
        a.set('caption','Select a station to filter the dashboard')
# A shared legend identifies the same station colors across the three plots.
dash=r.find('./dashboards/dashboard');zones=dash.find('zones')
for z in list(zones):
    if z.get('id')=='8':zones.remove(z)
z=E.SubElement(zones,'zone',{'h':'6500','id':'8','name':'01 Episode pulse','param':'[federated.airquality2023].[none:Station:nk]','type-v2':'color','w':'25000','x':'75000','y':'91000'})
zs=E.SubElement(z,'zone-style');E.SubElement(zs,'format',{'attr':'border-style','value':'none'})
for z in zones:
    if z.get('id')=='7':z.set('w','74000')
E.indent(r);tree.write(path,encoding='utf-8',xml_declaration=True)
print(path)
