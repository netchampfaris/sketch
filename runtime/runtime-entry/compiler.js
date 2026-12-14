// In-browser SFC compiler. Ticket 05 chose this pair: @vue/compiler-sfc
// (esm-browser) for the SFC, sucrase for type stripping.
import {
  parse,
  compileScript,
  compileStyleAsync,
  compileTemplate,
} from '@vue/compiler-sfc/dist/compiler-sfc.esm-browser.js'
import { transform } from 'sucrase'

const TS = { transforms: ['typescript'], disableESTransforms: true }
// The module registry runs each file as CommonJS, so an import cycle resolves
// the way it does in Node and in a bundler: the partly filled exports object.
const CJS = { transforms: ['imports'], disableESTransforms: true }

// Stable short id per filename, used as the scoped-style hash.
function scopeId(filename) {
  let h = 5381
  for (let i = 0; i < filename.length; i++) h = ((h << 5) + h + filename.charCodeAt(i)) | 0
  return (h >>> 0).toString(16).padStart(8, '0')
}

export function compileTS(filename, source) {
  try {
    return { code: transform(source, { ...TS, filePath: filename }).code, errors: [] }
  } catch (e) {
    return { code: '', errors: [fmt(filename, e)] }
  }
}

// ESM to CommonJS, for the module registry in boot.js.
export function toCJS(filename, source) {
  try {
    return { code: transform(source, { ...CJS, filePath: filename }).code, errors: [] }
  } catch (e) {
    return { code: '', errors: [fmt(filename, e)] }
  }
}

export async function compileSFC(filename, source) {
  const id = scopeId(filename)
  const { descriptor, errors } = parse(source, { filename, ignoreEmpty: false })
  // Ticket 05: check parse errors before compileScript, or a broken template
  // compiles into a component that renders wrong instead of failing.
  if (errors.length) return { code: '', css: '', blocks: [], errors: errors.map((e) => fmt(filename, e)) }
  // Read before compileScript, which transforms the template's AST in place (a v-if element becomes a branch).
  const variants = variantsIn(descriptor.template)

  const hasTS =
    descriptor.script?.lang === 'ts' || descriptor.scriptSetup?.lang === 'ts'
  const scopedStyle = descriptor.styles.some((s) => s.scoped)

  // A template-only SFC has no script, and compileScript throws on it.
  // Compile the template on its own and wrap it as the component.
  let code
  if (!descriptor.script && !descriptor.scriptSetup) {
    const t = compileTemplate({
      source: descriptor.template?.content ?? '',
      filename,
      id,
      scoped: scopedStyle,
    })
    if (t.errors.length) return { code: '', css: '', errors: t.errors.map((e) => fmt(filename, e)) }
    code = t.code + '\nconst __sfc__ = { render }\n'
  } else {
    let script
    try {
      script = compileScript(descriptor, { id, inlineTemplate: true, genDefaultAs: '__sfc__' })
    } catch (e) {
      return { code: '', css: '', errors: [fmt(filename, e)] }
    }
    code = script.content
  }
  if (hasTS) {
    const out = compileTS(filename, code)
    if (out.errors.length) return { code: '', css: '', errors: out.errors }
    code = out.code
  }

  let css = ''
  const cssErrors = []
  for (const style of descriptor.styles) {
    const res = await compileStyleAsync({
      source: style.content,
      filename,
      id: `data-v-${id}`,
      scoped: style.scoped,
    })
    if (res.errors.length) cssErrors.push(...res.errors.map((e) => fmt(filename, e)))
    css += res.code
  }
  if (cssErrors.length) return { code: '', css: '', errors: cssErrors }

  code += `\n__sfc__.__file = ${JSON.stringify(filename)}\n`
  if (scopedStyle) code += `__sfc__.__scopeId = ${JSON.stringify('data-v-' + id)}\n`
  code += 'export default __sfc__\n'
  // Custom blocks (`<variant … />`) are metadata; the compiler skips them, the Viewer reads them.
  const blocks = descriptor.customBlocks.map((b) => ({ type: b.type, attrs: { ...b.attrs } }))
  return { code, css, blocks, variants, errors: [] }
}

// Every `<Variants>` element the template writes, for the canvas's list of sets (runtime/variants/hosts.ts): its name
// (null when bound to anything but text), `default` and `branches` when written as text, its slot names, and offsets in
// the file: the element, the template's content, and the v-if, v-else or v-show on the element itself, so the Viewer
// can draw the tag on its own.
function variantsIn(template) {
  const out = []
  const walk = (node) => {
    if (node.type === ELEMENT && (node.tag === 'Variants' || node.tag === 'variants')) out.push(variantOf(node, template))
    for (const child of node.children ?? []) walk(child)
  }
  if (template?.ast) walk(template.ast)
  return out
}

const ELEMENT = 1
const ATTRIBUTE = 6
const DIRECTIVE = 7
const SHOWN_IF = new Set(['if', 'else-if', 'else', 'show'])
const span = (n) => [n.loc.start.offset, n.loc.end.offset]

function variantOf(node, template) {
  const slots = node.children
    .filter((c) => c.type === ELEMENT && c.tag === 'template')
    .flatMap((c) => c.props.filter((p) => p.type === DIRECTIVE && p.name === 'slot' && p.arg?.isStatic).map((p) => p.arg.content))
    .filter((name) => name !== 'default')
  return {
    name: textOf(node, 'name'),
    default: textOf(node, 'default') ?? undefined,
    branches: textOf(node, 'branches') ?? undefined,
    slots,
    at: span(node),
    template: span(template),
    shownIf: node.props.filter((p) => p.type === DIRECTIVE && SHOWN_IF.has(p.name)).map(span),
  }
}

// An attribute's text: written, or bound to a plain string (`:name="'Inbox'"`). Null otherwise.
function textOf(node, name) {
  for (const p of node.props) {
    if (p.type === ATTRIBUTE && p.name === name) return p.value?.content ?? ''
    if (p.type === DIRECTIVE && p.name === 'bind' && p.arg?.isStatic && p.arg.content === name) {
      const text = p.exp?.content.trim().match(/^(['"`])([^'"`$]*)\1$/)
      return text ? text[2] : null
    }
  }
  return null
}

function fmt(filename, e) {
  const loc = e.loc?.start || e.loc || {}
  return {
    file: filename,
    line: loc.line ?? null,
    column: loc.column ?? null,
    message: e.message || String(e),
  }
}
