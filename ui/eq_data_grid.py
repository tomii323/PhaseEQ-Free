"""Keyboard-operable EQ cells; registry projection and validation stay upstream."""
from __future__ import annotations

import math
from hashlib import sha256

import streamlit as st

from utils.eq_table_model import display_decimals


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
    .readonly.number {text-align:right;padding-right:1em}
    td.formatted-number {position:relative}
    td.formatted-number input:not(:focus) {color:transparent}
    .numeric-label {position:absolute;right:calc(1em + 5px);top:50%;transform:translateY(-50%);pointer-events:none}
    td.formatted-number:focus-within .numeric-label {display:none}
    td input[type=number] {appearance:textfield}
    td input[type=number]::-webkit-inner-spin-button,td input[type=number]::-webkit-outer-spin-button {appearance:none;margin:0}
    ''',
    js='''
    export default function({data, parentElement, setStateValue}) {
      const root = parentElement.querySelector('#eq-grid');
      const signature = JSON.stringify({...data, initial_edits:undefined});
      if (root._signature === signature) return;
      root._signature = signature;
      const rows = data.rows, columns = data.columns;
      const pending = JSON.parse(JSON.stringify(data.initial_edits ?? {}));
      const sent = new Map();
      let sort = null, direction = 1;
      const commit = (row, field, value) => {
        const id = row + ':' + field;
        if (sent.has(id) && Object.is(sent.get(id), value)) return;
        if (!sent.has(id) && Object.is(rows[row][field], value)) return;
        sent.set(id, value);
        (pending[row] ??= {})[field] = value;
        setStateValue('edited_rows', JSON.parse(JSON.stringify(pending)));
      };
      const displayValue = (row, field) => pending[row]?.[field] ?? rows[row][field];
      const formatNumber = new Intl.NumberFormat('en-US', {
        useGrouping:false, minimumFractionDigits:2, maximumFractionDigits:2,
        roundingMode:'halfExpand',
      });
      const formatted = (value, col) => col.decimals === 2 && typeof value === 'number'
        ? formatNumber.format(Object.is(value,-0) ? 0 : value) : String(value ?? '');
      const scroll = document.createElement('div'); scroll.className = 'scroll';
      const table = document.createElement('table'); table.setAttribute('aria-label', data.label);
      const head = table.createTHead().insertRow();
      const body = table.createTBody();
      const renderRows = () => {
        body.replaceChildren();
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
          for (const column of columns) {
            const col={...column,...data.cells?.[row]?.[column.key]};
            const td=tr.insertCell();td.dataset.field=col.key;
            const value=displayValue(row,col.key);
            const readonly=data.disabled || col.disabled;
            if (value == null && !col.required || readonly && col.kind !== 'checkbox') {
              const span=document.createElement('span');span.className=value == null?'unused':'readonly';
              if(value != null && col.kind === 'number')span.classList.add('number');
              span.textContent=value == null?'---':formatted(value,col);td.append(span);continue;
            }
            let input;
            if(col.kind === 'selectbox') {
              input=document.createElement('select');
              for(const option of col.options ?? []) {
                const el=document.createElement('option');el.value=String(option);el.textContent=String(option);input.append(el);
              }
              input.value=String(value);
              const parsed=()=> (col.options ?? []).find(option=>String(option)===input.value);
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
                  input.step=String(col.step ?? .1);
                  if(col.min!=null)input.min=String(col.min);
                  if(col.max!=null)input.max=String(col.max);
                  // Keep the input value intact so focus/selection never changes the stored precision.
                  if(col.decimals === 2) {
                    td.classList.add('formatted-number');numberLabel=document.createElement('span');
                    numberLabel.className='numeric-label';numberLabel.setAttribute('aria-hidden','true');
                    numberLabel.textContent=formatted(value,col);td.append(numberLabel);
                  }
                }
                const submit=()=>{
                  const v=input.type==='number'?input.value===''?null:Number(input.value):input.value;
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
                  submit();if(numberLabel)numberLabel.textContent=formatted(displayValue(row,col.key),col);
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
          th.setAttribute('aria-sort',direction===1?'ascending':'descending');renderRows();
        });th.append(button);head.append(th);
      }
      scroll.append(table);root.replaceChildren(scroll);renderRows();
    }
    ''',
)


def _clean(value):
    return None if isinstance(value, float) and not math.isfinite(value) else value


def data_editor(frame, *, key, column_config, disabled, on_change, args, cell_config=None, **_layout):
    """Keep the existing edited_rows callback contract with keyboard-ready cells."""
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
                      'initial_edits': initial_edits,
                      'disabled': disabled is True,
                      'label': 'EQ'}, key=key, default={'edited_rows': initial_edits},
                 on_edited_rows_change=lambda: on_change(*args), width='stretch', height='content')
