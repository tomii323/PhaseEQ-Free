"""Keyboard-operable EQ cells; registry projection and validation stay upstream."""
from __future__ import annotations

import math
from hashlib import sha256

import streamlit as st

from utils.eq_table_model import display_decimals
from utils.display_rounding import DISPLAY_NUMBER_JAVASCRIPT
from ui.eq_grid_header import EXPANDED_GRID_HEADER_JAVASCRIPT


def _declare_grid(*, html, css, js):
    # A live source update must not overwrite a different definition by name.
    revision = sha256('\0'.join((html, css, js)).encode('utf-8')).hexdigest()
    return st.components.v2.component(f'phaseeq_eq_data_grid_{revision}', html=html, css=css, js=js)


_GRID = _declare_grid(
    html='<div id="eq-grid"></div>',
    css='''
    * {box-sizing:border-box}
    .scroll {overflow:auto;max-height:330px;border:1px solid var(--st-border-color,#7775);border-radius:5px}
    table {border-collapse:collapse;width:100%;font:14px var(--st-font,sans-serif);color:var(--st-text-color);white-space:nowrap}
    th {position:sticky;top:0;z-index:1;background:var(--st-secondary-background-color);white-space:normal;word-break:keep-all}
    th,td {border-bottom:1px solid var(--st-border-color,#7775);padding:3px 5px;height:35px;text-align:center;vertical-align:middle}
    th button {font:inherit;color:inherit;background:none;border:0;padding:4px;cursor:pointer;text-align:center;width:100%}
    th.number button {text-align:right;padding-right:1em}
    td input:not([type=checkbox]),td select {font:inherit;color:inherit;background:var(--st-background-color);border:1px solid transparent;border-radius:3px;width:100%;min-width:72px;padding:5px 4px;text-align:center}
    td input[type=number] {text-align:right;min-width:85px;padding-right:1em}
    td select {width:auto;min-width:100%;text-align-last:center}
    td input:focus,td select:focus {outline:2px solid var(--st-primary-color);outline-offset:-1px}
    td input[type=checkbox] {accent-color:var(--st-primary-color);margin:0 8px}
    .unused {color:var(--st-text-color);opacity:.6;display:block;padding:5px}
    .readonly {display:block;padding:5px}
    .readonly.wrapped {white-space:normal;overflow-wrap:anywhere;line-height:1.3}
    .readonly.lines {white-space:pre;line-height:1.3;padding:2px;text-align:left;font-size:13px}
    .cell-navigation {font:inherit;color:inherit;background:var(--st-secondary-background-color);border:1px solid var(--st-border-color,#7775);border-radius:5px;padding:4px 6px;cursor:pointer;text-decoration:none;display:inline-block;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .cell-navigation:disabled {opacity:.45;cursor:default}
    .readonly.number {text-align:right;padding-right:1em}
    td.formatted-number {position:relative}
    td.formatted-number input:not(:focus) {color:transparent}
    .numeric-label {position:absolute;right:calc(1em + 5px);top:50%;transform:translateY(-50%);pointer-events:none}
    td.formatted-number:focus-within .numeric-label {display:none}
    td input[type=number] {appearance:textfield}
    td input[type=number]::-webkit-inner-spin-button,td input[type=number]::-webkit-outer-spin-button {appearance:none;margin:0}
    .compact table {table-layout:fixed}
    .compact th button {white-space:pre-line;line-height:1.2}
    .compact td input:not([type=checkbox]),.compact td select {min-width:0;width:100%;padding:4px 3px}
    .compact td input[type=number],.compact .readonly.number {padding-right:.4em}
    .compact .numeric-label {right:calc(.4em + 5px);max-width:calc(100% - 15px);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .compact th:first-child,.compact td:first-child {position:sticky;left:0;background:var(--st-secondary-background-color);z-index:1}
    .compact th:first-child {z-index:2}
    .compact td:first-child .readonly {white-space:pre-line;line-height:1.2}
    tr[data-category] {--category-background:color-mix(in srgb,var(--st-text-color) 3%,var(--st-background-color))}
    tr[data-category][data-category-tone="1"] {--category-background:color-mix(in srgb,var(--st-text-color) 8%,var(--st-background-color))}
    tr[data-category][data-category-colored] {--category-background:color-mix(in srgb,var(--category-accent) 18%,var(--st-background-color))}
    tr[data-category] td {background:var(--category-background)}
    .compact tr[data-category] td:first-child {background:var(--category-background)}
    tr.category-start td {border-top:3px solid color-mix(in srgb,var(--st-text-color) 38%,var(--st-background-color))}
    ''',
    js=DISPLAY_NUMBER_JAVASCRIPT + EXPANDED_GRID_HEADER_JAVASCRIPT + '''
    export default function({data, parentElement, setStateValue}) {
      const root = parentElement.querySelector('#eq-grid');
      root._headerCleanup?.();
      root._headerCleanup=undefined;
      const followHeader=()=>{root._headerCleanup=followExpandedGridHeader(root,data);return root._headerCleanup;};
      root._displayOverrides = data.display_overrides ?? {};
      const applyOverrides = () => {
        for(const [row, fields] of Object.entries(root._displayOverrides)) {
          for(const [field, value] of Object.entries(fields)) {
            const td=root.querySelector(`tr[data-source-row="${row}"] td[data-field="${field}"]`);
            const label=td?.querySelector('.numeric-label,.readonly,.unused');
            if(label)label.textContent=String(value);
          }
        }
      };
      const signature = JSON.stringify({...data, initial_edits:undefined, display_overrides:undefined});
      if (root._signature === signature) {applyOverrides();return followHeader();}
      root._signature = signature;
      const rows = data.rows, columns = data.columns;
      const pending = JSON.parse(JSON.stringify(data.initial_edits ?? {}));
      const sent = new Map();
      const links = new Map();
      for(const group of data.cell_links ?? []) {
        for(const [row,field] of group)links.set(row+':'+field,group);
      }
      let sort = null, direction = 1;
      const commit = (row, field, value) => {
        const id = row + ':' + field;
        if (sent.has(id) && Object.is(sent.get(id), value)) return;
        if (!sent.has(id) && Object.is(displayValue(row,field), value)) return;
        // One shared setting is sent atomically. Keep sibling inputs mounted
        // so a following edit cannot be lost to a server projection remount.
        for(const [linkedRow,linkedField] of links.get(id) ?? [[row,field]]) {
          sent.set(linkedRow+':'+linkedField, value);
          (pending[linkedRow] ??= {})[linkedField] = value;
          if(linkedRow===row && linkedField===field)continue;
          const td=root.querySelector(`tr[data-source-row="${linkedRow}"] td[data-field="${linkedField}"]`);
          const input=td?.querySelector('input,select');
          if(input) {
            if(input.type==='checkbox')input.checked=Boolean(value);
            else if(input.value!==String(value))input.value=String(value);
            input.title=String(value);
          }
          const label=td?.querySelector('.numeric-label');
          const col={...columns.find(item=>item.key===linkedField),...data.cells?.[linkedRow]?.[linkedField]};
          if(label)label.textContent=formatted(value,col);
          if(col.shared_reference && td?.querySelector('.readonly'))
            td.querySelector('.readonly').title=col.shared_reference+' · '+String(value);
        }
        setStateValue('edited_rows', JSON.parse(JSON.stringify(pending)));
      };
      const displayValue = (row, field) => pending[row]?.[field] ?? rows[row][field];
      const formatted = (value, col) => formatDisplayNumber(value, col.decimals);
      const scroll = document.createElement('div'); scroll.className = 'scroll';
      if(data.max_height === 0)scroll.style.maxHeight='none';
      else if(data.max_height)scroll.style.maxHeight=data.max_height+'px';
      if(data.column_widths)scroll.classList.add('compact');
      const table = document.createElement('table'); table.setAttribute('aria-label', data.label);
      if(data.column_widths) {
        const group=document.createElement('colgroup');let total=0;
        for(const col of columns) {
          const width=data.column_widths[col.key] ?? 110;
          const item=document.createElement('col');item.style.width=width+'px';group.append(item);total+=width;
        }
        table.append(group);table.style.minWidth=total+'px';table.style.width=total+'px';
      }
      const head = table.createTHead().insertRow();
      const body = table.createTBody();
      const renderRows = () => {
        body.replaceChildren();
        const groups = data.row_groups ?? [];
        const tones = new Map([...new Set(groups)].map((group,index)=>[group,index%2]));
        let previousGroup;
        let indices = rows.map((_, index) => index);
        if (sort !== null) indices.sort((a,b) => {
          const x=displayValue(a,sort),y=displayValue(b,sort);
          if(x == null) return y == null ? a-b : 1;
          if(y == null) return -1;
          const delta = typeof x === 'number' && typeof y === 'number' ? x-y :
            String(x).localeCompare(String(y),undefined,{numeric:true});
          return delta ? direction*delta : a-b;
        });
        for (const row of indices) {
          const tr=body.insertRow();tr.dataset.sourceRow=String(row);
          if(data.row_ids?.[row])tr.dataset.rowId=data.row_ids[row];
          const group = groups[row];
          if(group != null) {
            tr.dataset.category=group;tr.dataset.categoryTone=String(tones.get(group));
            const accent=data.row_group_colors?.[group];
            if(accent) {tr.dataset.categoryColored='true';tr.style.setProperty('--category-accent',accent);}
            if(previousGroup != null && previousGroup !== group)tr.classList.add('category-start');
          }
          previousGroup=group;
          for (const column of columns) {
            const col={...column,...data.cells?.[row]?.[column.key]};
            const td=tr.insertCell();td.dataset.field=col.key;
            const value=displayValue(row,col.key);
            const readonly=data.disabled || col.disabled;
            if(col.kind === 'navigation') {
              const control=document.createElement(col.href && !col.request ? 'a':'button');
              control.className='cell-navigation';control.textContent=String(value ?? '---');
              control.title=col.help ?? String(value ?? '');
              if(control.tagName==='A') {control.href=col.href;control.target='phaseeq_assignment_workspace';}
              else {control.type='button';control.disabled=Boolean(col.disabled);
                control.addEventListener('click',()=>setStateValue('navigation_action',{row,field:col.key,nonce:Date.now()}));}
              td.append(control);continue;
            }
            if (value == null && !col.required || readonly && col.kind !== 'checkbox') {
              const span=document.createElement('span');span.className=value == null?'unused':'readonly';
              if(col.wrap)span.classList.add('wrapped');
              if(col.lines)span.classList.add('lines');
              if(value != null && col.kind === 'number')span.classList.add('number');
              span.textContent=col.shared_reference?'←':value == null?'---':formatted(value,col);
              if(col.shared_reference)span.title=col.shared_reference+' · '+String(value);
              else if(col.help)span.title=col.help;
              td.append(span);continue;
            }
            let input;
            if(col.kind === 'selectbox') {
              input=document.createElement('select');
              for(const option of col.options ?? []) {
                const el=document.createElement('option');el.value=String(option);
                el.textContent=col.option_labels?.[option] ?? String(option);el.title=String(option);input.append(el);
              }
              input.value=String(value);
              input.title=String(value ?? '');
              const parsed=()=> {input.title=input.value;return (col.options ?? []).find(option=>String(option)===input.value);};
              input.addEventListener('change',()=>commit(row,col.key,parsed()));
              input.addEventListener('keydown',event=>{
                if(event.key==='ArrowUp'||event.key==='ArrowDown') {
                  event.preventDefault();
                  input.selectedIndex=Math.max(0,Math.min(input.options.length-1,input.selectedIndex+(event.key==='ArrowUp'?-1:1)));
                } else if(event.key==='Enter') {event.preventDefault();commit(row,col.key,parsed());input.blur();}
                else if(event.key==='Escape') {event.preventDefault();input.value=String(displayValue(row,col.key));input.blur();}
              });
              input.addEventListener('blur',()=>commit(row,col.key,parsed()));
            } else {
              input=document.createElement('input');
              input.type=col.kind==='checkbox'?'checkbox':col.kind==='number'?'number':'text';
              if(input.type==='checkbox') {
                input.checked=Boolean(value);input.addEventListener('change',()=>commit(row,col.key,input.checked));
              } else {
                input.value=String(value ?? '');
                let numberLabel;
                if(input.type==='number') {
                  input.title=String(value ?? '');
                  input.step=String(col.step ?? .1);
                  if(col.min!=null)input.min=String(col.min);
                  if(col.max!=null)input.max=String(col.max);
                  // Keep the input value intact so focus/selection never changes the stored precision.
                  if(col.decimals != null) {
                    td.classList.add('formatted-number');numberLabel=document.createElement('span');
                    numberLabel.className='numeric-label';numberLabel.setAttribute('aria-hidden','true');
                    numberLabel.textContent=formatted(value,col);td.append(numberLabel);
                  }
                }
                const submit=()=>{
                  const v=input.type==='number'?input.value===''?null:Number(input.value):input.value;
                  if(input.type==='number')input.title=input.value;
                  commit(row,col.key,v);
                };
                input.addEventListener('change',submit);
                input.addEventListener('keydown',event=>{
                  if(input.type==='number' && (event.key==='ArrowUp'||event.key==='ArrowDown')) {
                    event.preventDefault();
                    const value=Number(input.value),step=col.step ?? .1;
                    if(!input.value || !Number.isFinite(value))return;
                    let next=Number((value+(event.key==='ArrowUp'?step:-step)).toPrecision(14));
                    if(col.min!=null)next=Math.max(col.min,next);
                    if(col.max!=null)next=Math.min(col.max,next);
                    input.value=String(next);
                  } else if(event.key==='Enter') {event.preventDefault();submit();input.blur();}
                  else if(event.key==='Escape') {event.preventDefault();input.value=String(displayValue(row,col.key));input.blur();}
                });
                input.addEventListener('blur',()=>{
                  submit();if(numberLabel)numberLabel.textContent=root._displayOverrides?.[row]?.[col.key] ?? formatted(displayValue(row,col.key),col);
                });
              }
            }
            input.disabled=Boolean(readonly);
            input.setAttribute('aria-label', col.label+' · '+(row+1));
            td.append(input);
          }
        }
      };
      for (const col of columns) {
        const th=document.createElement('th');
        if(col.kind === 'number')th.classList.add('number');
        const button=document.createElement('button');button.type='button';button.textContent=col.label;
        button.addEventListener('click',()=>{
          direction=sort===col.key?-direction:1;sort=col.key;
          for(const header of head.cells)header.removeAttribute('aria-sort');
          th.setAttribute('aria-sort',direction===1?'ascending':'descending');renderRows();applyOverrides();
        });th.append(button);head.append(th);
      }
      scroll.append(table);root.replaceChildren(scroll);renderRows();applyOverrides();
      return followHeader();
    }
    ''',
)


def _clean(value):
    return None if isinstance(value, float) and not math.isfinite(value) else value


def data_editor(frame, *, key, column_config, disabled, on_change, args, cell_config=None,
                label='EQ', max_height=None, column_widths=None, display_overrides=None, row_ids=None, row_groups=None, row_group_colors=None, cell_links=None, on_navigation=None, sticky_header=False, **_layout):
    """Keep edited_rows callbacks; max_height=0 expands every row."""
    records = [{name: _clean(value) for name, value in row.items()} for row in frame.to_dict('records')]
    disabled_fields = set(disabled) if not isinstance(disabled, bool) else set()
    columns = []
    for name in frame.columns:
        config = column_config.get(name, {})
        if name in column_config and config is None:
            continue
        config = config or {}
        kind = config.get('type_config', {})
        columns.append({'key': name, 'label': config.get('label') or name,
            'kind': kind.get('type', 'text'), 'options': kind.get('options'),
            'min': kind.get('min_value'), 'max': kind.get('max_value'), 'step': kind.get('step'),
            'decimals': display_decimals(name),
            'required': config.get('required', False),
            'disabled': name in disabled_fields or config.get('disabled', False)})
    # Preserve cumulative edits when updated assets replace the component instance.
    initial_edits = st.session_state.get(key, {}).get('edited_rows', {})
    return _GRID(data={'rows': records, 'columns': columns, 'cells': cell_config,
                      'initial_edits': initial_edits, 'display_overrides': display_overrides, 'row_ids': row_ids, 'row_groups': row_groups,
                      'row_group_colors': row_group_colors,
                      'cell_links': cell_links,
                      'disabled': disabled is True,
                      'label': label, 'max_height': max_height, 'column_widths': column_widths,
                      'sticky_header': sticky_header}, key=key, default={'edited_rows': initial_edits},
                 on_edited_rows_change=lambda: on_change(*args),
                 on_navigation_action_change=on_navigation or (lambda: None), width='stretch', height='content')
