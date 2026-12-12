from pathlib import Path
import csv, collections, datetime as dt, statistics, json, xml.etree.ElementTree as E, zipfile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
OUT = ROOT / 'Pittsburgh_Air_Quality_Midterm.twb'
stations = {r['station_id']:r for r in csv.DictReader((DATA/'stations.csv').open(encoding='utf-8-sig'))}
raw = list(csv.DictReader((DATA/'daily_monitor_observations.csv').open(encoding='utf-8-sig')))
records = [r for r in raw if r['sample_duration']=='24-HR BLK AVG' and r['screening_status']=='passes_project_screen']
keys = [(r['station_id'],r['date_local']) for r in records]
assert len(keys)==len(set(keys)), 'More than one stream per station/day'
lookup = dict(zip(keys,records))
ids = sorted({r['station_id'] for r in records})
baseline_start, baseline_end = '2023-06-16','2023-06-24'
case_start, case_end = '2023-06-25','2023-07-03'
baseline = {s:statistics.mean(float(r['mean_pm25_ug_m3']) for r in records if r['station_id']==s and baseline_start<=r['date_local']<=baseline_end) for s in ids}
fields = [('Station','string'),('Date','date'),('Day','string'),('PM25','real'),('Period','string'),('Baseline','real'),('Available','integer'),('Coverage','real'),('Latitude','real'),('Longitude','real'),('Method','string'),('POC','string')]
case_counts = collections.Counter(r['station_id'] for r in records if case_start<=r['date_local']<=case_end)
rows=[]
for s in ids:
    for n in range(365):
        date=(dt.date(2023,1,1)+dt.timedelta(days=n)).isoformat()
        r=lookup.get((s,date)); st=stations[s]
        rows.append(dict(Station=st['site_name'],Date=date,Day=date[5:].replace('-', '/'),PM25=r['mean_pm25_ug_m3'] if r else '',Period='2 Episode' if case_start<=date<=case_end else '1 Prior nine days' if baseline_start<=date<=baseline_end else '3 Other dates',Baseline=round(baseline[s],5),Available=int(r is not None),Coverage=case_counts[s]/9*100,Latitude=st['latitude'],Longitude=st['longitude'],Method=r['method_code'] if r else '',POC=r['poc'] if r else ''))
with (DATA/'tableau_daily.csv').open('w',newline='',encoding='utf-8') as f:
    w=csv.DictWriter(f,fieldnames=[x[0] for x in fields]);w.writeheader();w.writerows(rows)
evidence={'source':'EPA AQS parameter 88101 daily summaries, team Drive snapshot November 11 2026','annual_screened_records':len(records),'stations':len(ids),'case_records':sum(case_counts.values()),'expected_case_cells':len(ids)*9,'baseline':{},'case':{}}
for s in ids:
    a=[r for r in records if r['station_id']==s and case_start<=r['date_local']<=case_end]
    b=[r for r in records if r['station_id']==s and baseline_start<=r['date_local']<=baseline_end]
    evidence['baseline'][stations[s]['site_name']]={'n':len(b),'mean':baseline[s]}
    evidence['case'][stations[s]['site_name']]={'n':len(a),'mean':statistics.mean(float(r['mean_pm25_ug_m3']) for r in a),'peak':max(float(r['mean_pm25_ug_m3']) for r in a)}
(ROOT/'analysis_checks.json').write_text(json.dumps(evidence,indent=2))

def sub(p,tag,attrs=None,text=None):
    n=E.SubElement(p,tag,attrs or {});n.text=text;return n
wb=E.Element('workbook',{'original-version':'18.1','source-build':'2026.2.2 (20262.26.0819.2015)','source-platform':'win','version':'18.1'})
prefs=sub(wb,'preferences');sub(prefs,'preference',{'name':'ui.encoding.shelf.height','value':'24'});sub(prefs,'preference',{'name':'ui.shelf.height','value':'26'})
sources=sub(wb,'datasources'); dsname='federated.airquality2023'
ds=sub(sources,'datasource',{'caption':'EPA PM2.5 | Six continuous stations | 2023','inline':'true','name':dsname,'version':'18.1'})
con=sub(ds,'connection',{'class':'federated'});nc=sub(sub(con,'named-connections'),'named-connection',{'caption':'tableau_daily','name':'textscan.airquality2023'})
sub(nc,'connection',{'class':'textscan','directory':str(DATA).replace('\\','/'),'filename':'tableau_daily.csv','server':'','workgroup-auth-mode':'as-is'})
rel=sub(con,'relation',{'connection':'textscan.airquality2023','name':'tableau_daily.csv','table':'[tableau_daily#csv]','type':'table'})
cols=sub(rel,'columns',{'character-set':'UTF-8','header':'yes','locale':'en_US','separator':','})
for i,(name,typ) in enumerate(fields):sub(cols,'column',{'datatype':typ,'name':name,'ordinal':str(i)})
sub(ds,'aliases',{'enabled':'yes'})
captions={'PM25':'Daily PM2.5 (µg/m³)','Baseline':'Prior nine-day mean (µg/m³)','Coverage':'Episode data coverage (%)','Available':'Available station-days'}
for name,typ in fields:
    attrs={'datatype':typ,'name':f'[{name}]','role':'dimension' if typ in ('string','date') else 'measure','type':'nominal' if typ in ('string','date') else 'quantitative'}
    if name in captions:attrs['caption']=captions[name]
    sub(ds,'column',attrs)
works=sub(wb,'worksheets');sheet_names=[]
def instance(field,agg='none',kind='nk'):
    return f'[{agg}:{field}:{kind}]'
def ref(ins):return f'[{dsname}].{ins}'
def sheet(name,title,row,col,mark,enc,period='episode',color='#B78316'):
    sheet_names.append(name);s=sub(works,'worksheet',{'name':name});title_el=sub(sub(sub(s,'layout-options'),'title'),'formatted-text');sub(title_el,'run',{'fontname':'Arial','fontsize':'13','bold':'true'},title)
    table=sub(s,'table');view=sub(table,'view');sub(sub(view,'datasources'),'datasource',{'caption':'EPA PM2.5 | Six continuous stations | 2023','name':dsname})
    dep=sub(view,'datasource-dependencies',{'datasource':dsname})
    for c in ds.findall('column'):dep.append(E.fromstring(E.tostring(c)))
    instances=set([row,col]+[v for k,v in enc])-{''}
    instances.add(instance('Period'))
    for ins in sorted(instances):
        agg,f,k=ins[1:-1].split(':');sub(dep,'column-instance',{'column':f'[{f}]','derivation':{'none':'None','avg':'Avg','sum':'Sum','max':'Max','min':'Min'}.get(agg,agg),'name':ins,'pivot':'key','type':'quantitative' if k=='qk' else 'ordinal' if k=='ok' else 'nominal'})
    if period:
        filt=sub(view,'filter',{'class':'categorical','column':ref(instance('Period'))})
        vals=['2 Episode'] if period=='episode' else ['1 Prior nine days','2 Episode']
        parent=filt if len(vals)==1 else sub(filt,'groupfilter',{'function':'union','user:ui-domain':'database'})
        for val in vals:sub(parent,'groupfilter',{'function':'member','level':instance('Period'),'member':'"'+val+'"'})
    sub(view,'aggregation',{'value':'true'})
    style=sub(table,'style')
    axis=sub(style,'style-rule',{'element':'axis'});sub(axis,'format',{'attr':'font-family','value':'Arial'});sub(axis,'format',{'attr':'font-size','value':'10'})
    pane=sub(sub(table,'panes'),'pane',{'selection-relaxation-option':'selection-relaxation-allow'});sub(sub(pane,'view'),'breakdown',{'value':'auto'});sub(pane,'mark',{'class':mark});encs=sub(pane,'encodings')
    for tag,ins in enc:sub(encs,tag,{'column':ref(ins)})
    st=sub(sub(pane,'style'),'style-rule',{'element':'mark'});sub(st,'format',{'attr':'mark-color','value':color});sub(st,'format',{'attr':'mark-labels-show','value':'false'})
    sub(table,'rows',text=ref(row) if row else '');sub(table,'cols',text=ref(col) if col else '')
    return s
sheet('01 Episode pulse','Daily PM2.5 | June 25 to July 3, 2023',instance('PM25','avg','qk'),instance('Date','none','qk'),'Line',[('color',instance('Station'))])
sheet('02 Station day heatmap','Station × day | Blank cell = unavailable measurement',instance('Station'),instance('Day'),'Square',[('color',instance('PM25','avg','qk')),('text',instance('PM25','avg','qk')),('tooltip',instance('Available','sum','qk'))])
sheet('03 Baseline to episode','Mean PM2.5 | June 16–24 compared with June 25–July 3',instance('PM25','avg','qk'),instance('Period'),'Line',[('color',instance('Station')),('tooltip',instance('Available','sum','qk'))],period='compare')
sheet('04 Peak and coverage','Prior-period mean vs episode peak | Bubble size = data coverage',instance('PM25','max','qk'),instance('Baseline','avg','qk'),'Circle',[('color',instance('Station')),('size',instance('Coverage','avg','qk')),('text',instance('Station')),('tooltip',instance('Coverage','avg','qk'))])
sheet('05 Annual context','Daily PM2.5 throughout 2023 | Six continuous monitoring stations',instance('PM25','avg','qk'),instance('Date','none','qk'),'Line',[('color',instance('Station'))],period=None)
dashboards=sub(wb,'dashboards');dash=sub(dashboards,'dashboard',{'name':'2023 smoke episode | Explore'});sub(dash,'style');sub(dash,'size',{'maxheight':'750','maxwidth':'1200','minheight':'750','minwidth':'1200'});zones=sub(dash,'zones')
def zone(i,x,y,w,h,name=None,text=None,size=14):
    attrs={'id':str(i),'x':str(x),'y':str(y),'w':str(w),'h':str(h)}
    if name:attrs['name']=name
    else:attrs['type-v2']='text'
    z=sub(zones,'zone',attrs)
    if text:sub(sub(z,'formatted-text'),'run',{'fontname':'Arial','fontsize':str(size),'fontcolor':'#252525'},text)
    zs=sub(z,'zone-style');sub(zs,'format',{'attr':'border-style','value':'none'});sub(zs,'format',{'attr':'margin','value':'8'})
zone(1,0,0,100000,6500,text='PITTSBURGH AIR QUALITY  |  June 2023 smoke episode',size=22)
zone(2,0,6500,100000,5000,text='EPA daily PM2.5 · Six continuous stations across Allegheny County · Select marks to inspect station, date and coverage',size=12)
zone(3,0,11500,56000,39000,sheet_names[0]);zone(4,56000,11500,44000,39000,sheet_names[1]);zone(5,0,50500,50000,40500,sheet_names[2]);zone(6,50000,50500,50000,40500,sheet_names[3])
zone(7,0,91000,100000,9000,text='Source: team EPA AQS 88101 extract. Prior period = June 16–24; episode = June 25–July 3.\n53 of 54 station-days available. Descriptive station comparisons; monitor locations do not establish neighborhood exposure.',size=11)
windows=sub(wb,'windows')
for name in sheet_names:
    win=sub(windows,'window',{'class':'worksheet','name':name});cards=sub(win,'cards');left=sub(cards,'edge',{'name':'left'});strip=sub(left,'strip',{'size':'160'})
    for typ in ['pages','filters','marks']:sub(strip,'card',{'type':typ})
    top=sub(cards,'edge',{'name':'top'})
    for typ in ['columns','rows','title']:sub(sub(top,'strip',{'size':'31' if typ=='title' else '2147483647'}),'card',{'type':typ})
    sub(sub(win,'viewpoint'),'zoom',{'type':'entire-view'})
# Dashboard window state is created by Tableau on first open.
E.register_namespace('user','http://www.tableausoftware.com/xml/user')
wb.set('xmlns:user','http://www.tableausoftware.com/xml/user')
E.indent(wb);E.ElementTree(wb).write(OUT,encoding='utf-8',xml_declaration=True)
with zipfile.ZipFile(ROOT/'Pittsburgh_Air_Quality_Midterm.twbx','w',zipfile.ZIP_DEFLATED) as z:
    # Packaged workbook uses a relative CSV connection.
    packaged=E.fromstring(E.tostring(wb));packaged.find('.//named-connection/connection').set('directory','Data')
    z.writestr(OUT.name,E.tostring(packaged,encoding='utf-8',xml_declaration=True));z.write(DATA/'tableau_daily.csv','Data/tableau_daily.csv')
print(json.dumps(evidence,indent=2));print(OUT)



