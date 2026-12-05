-- Pandoc Lua filter for the Typst writer: keep our font-size spans.
-- The transcripts use <span class="big">…</span> and <span class="small">…</span>
-- (see scripts/style.css); pandoc's Typst writer drops span classes, so wrap
-- their content in #text(...)[…] here.

local styles = {
  big   = '#text(size: 1.2em)[',
  small = '#text(size: 0.85em, fill: rgb("#57534e"))[',
}

function Span(el)
  for _, class in ipairs(el.classes) do
    local open = styles[class]
    if open then
      local out = { pandoc.RawInline('typst', open) }
      for _, inline in ipairs(el.content) do table.insert(out, inline) end
      table.insert(out, pandoc.RawInline('typst', ']'))
      return out
    end
  end
end
