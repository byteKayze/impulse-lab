#!/usr/bin/env python3
"""Render a data-only results graphic (SVG) from measured summary; no manual values."""
import argparse,html,json,pathlib
p=argparse.ArgumentParser(description=__doc__);p.add_argument('summary',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();d=json.loads(a.summary.read_text());m=d['metrics'];e=d['examples'];out=[]
def add(s):out.append(s)
def txt(x,y,text,size=18,color='#f4f3ef',weight=400):add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}">{html.escape(str(text))}</text>')
add('<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="780" viewBox="0 0 1400 780" role="img" aria-label="IMPULSE benchmark measured results"><rect width="1400" height="780" rx="24" fill="#16191d"/><g font-family="Inter,Arial,sans-serif">')
add('<path d="M72 94 L91 52 L104 88 L127 33 L147 94" fill="none" stroke="#ff7350" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>');txt(171,66,'IMPULSE',36,'#ff7350',700);txt(171,94,'CPU inference research  /  actual paired runs',19,'#b7b9b9');txt(72,152,'Один CPU. Одна модель. Два пути декодирования.',32,weight=700)
txt(72,183,f'{d["all_executions"]} выполнений · {d["holdout_prompts"]} holdout × {d["holdout_repeats"]} повтора · Qwen 0.5B Q4_K_M',19,'#adb1b3')
maxv=max(m[k]['sum_prompt_medians_wall_s'] for k in m)
for i,(key,label,col) in enumerate([('plain','Обычный режим','#b7b9bc'),('fixed','Фиксированные n-граммы','#7798c9'),('routed','Замороженная политика','#ff7350')]):
 y=245+i*80;val=m[key]['sum_prompt_medians_wall_s'];txt(72,y,label,21,weight=600);add(f'<rect x="390" y="{y-24}" width="{660*val/maxv:.1f}" height="35" rx="8" fill="{col}"/>');txt(1082,y,f'{val:.3f} с',24,col,700)
txt(72,495,'Сумма медиан времени HTTP-запроса, ниже — лучше. Загрузка модели отдельно.',17,'#adb1b3')
cap=d['meta']['tokens']
at_cap=all(x['tokens_plain']==x['tokens_fixed']==cap for x in e)
short_scope=f'{cap} токенов' if at_cap else f'до {cap} токенов'
prefix_scope=f'Паритет {cap}-токенных префиксов' if at_cap else f'Паритет префиксов до {cap} токенов'
for i,(x,k,label) in enumerate([(72,'routed',f'Gate: паритет {short_scope}'),(510,'fixed',f'Fixed: паритет {short_scope}'),(945,'routed','Cold: модель + запрос')]):
 add(f'<rect x="{x}" y="530" width="380" height="124" rx="16" fill="#252a2e"/>');txt(x+20,561,label,18,'#b7b9b9',600)
 if i<2:
  n=d[k+'_exact_parity_prompts'];txt(x+20,615,f'{n}/{d["holdout_prompts"]}',38,'#ff7350' if n<d['holdout_prompts'] else '#ace2b2',700)
 else:
  txt(x+20,611,f'{m[k]["median_cold_ready_plus_request_s"]:.2f} с',36,'#ff7350',700);txt(x+20,636,'медиана routed',14,'#adb1b3')
if d['routed_equivalent_speedup'] is None: footer=f'{prefix_scope} нарушен: эквивалентное ускорение НЕ заявляется.'
else: footer=f'{prefix_scope} (routed): request {d["routed_equivalent_speedup"]:.3f}×; cold {d["routed_equivalent_cold_speedup"]:.3f}×.'
txt(72,700,footer,20,'#f4f3ef',700);txt(72,736,'Routed = выбор уже измеренных парных наблюдений по DEV-policy, не третий прогон. Не переносить на 35B или иной CPU.',16,'#adb1b3');add('</g></svg>');a.output.write_text(''.join(out)+'\n')
