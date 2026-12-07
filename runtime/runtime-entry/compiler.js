// In-browser SFC compiler. Ticket 05 chose this pair: @vue/compiler-sfc
// (esm-browser) for the SFC, sucrase for type stripping.
import {
  parse,
  compileScript,
  compileStyleAsync,
  compileTemplate,
} from '@vue/compiler-sfc/dist/compiler-sfc.esm-browser.js'
import { transform } from 'sucrase'
import { init, parse as lex } from 'es-module-lexer'

const TS = { transforms: ['typescript'], disableESTransforms: true }
// The module registry runs each file as CommonJS, so an import cycle resolves
// the way it does in Node and in a bundler: the partly filled exports object.
const CJS = { transforms: ['imports'], disableESTransforms: true }
// Template comments are dropped, as Vite's production build drops them. The
// browser build of compiler-sfc keeps them by default, and a comment beside a
// component's single root element makes it a fragment, so the class its parent
// passes is lost.
const NO_COMMENTS = { comments: false }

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

// es-module-lexer reads a module the way the engine does, so text that only
// looks like an import, in a comment, a string, a template literal or template
// text, is never taken for one. Its wasm loads once, before the first call.
await init

// The specifiers a compiled module imports, re-exports from or loads with a
// literal import(). `statement` is the whole static statement, for the
// named-export check in boot.js; a dynamic import has none.
export function lexImports(filename, code) {
  try {
    const imports = lex(code)[0]
      .filter((i) => i.n !== undefined)
      .map((i) => ({ specifier: i.n, statement: i.d === -1 ? code.slice(i.ss, i.se) : '' }))
    return { imports, errors: [] }
  } catch (e) {
    return { imports: [], errors: [fmt(filename, e)] }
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
  const { descriptor, errors } = parse(source, { filename, ignoreEmpty: false, templateParseOptions: NO_COMMENTS })
  // Ticket 05: check parse errors before compileScript, or a broken template
  // compiles into a component that renders wrong instead of failing.
  if (errors.length) return { code: '', css: '', blocks: [], errors: errors.map((e) => fmt(filename, e)) }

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
      compilerOptions: NO_COMMENTS,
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
  return { code, css, blocks, errors: [] }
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
