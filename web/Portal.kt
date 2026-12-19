@file:Suppress("UnsafeCastFromDynamic")
external val document: dynamic
external val window: dynamic
external val navigator: dynamic

private fun id(key: String): dynamic = document.getElementById(key)
private fun each(selector: String, action: (dynamic) -> Unit) {
    document.querySelectorAll(selector).forEach(action)
}
private fun preference(key: String): String? = try {
    window.localStorage.getItem("apkm-" + key)
} catch (_: Throwable) { null }

private fun remember(key: String, value: String) {
    try { window.localStorage.setItem("apkm-" + key, value) } catch (_: Throwable) {}
}

private var english = false
private fun language(en: Boolean) {
    english = en
    document.documentElement.lang = if (en) "en" else "zh-CN"
    document.title = if (en) "APKM · Android package manager" else "APKM · Android 应用包管理器"
    each("[data-en]") {
        if (it.dataset.zh == null) it.dataset.zh = it.textContent
        it.textContent = if (en) it.dataset.en else it.dataset.zh
    }
    each("[data-label]") {
        if (it.dataset.original == null) it.dataset.original = it.getAttribute("aria-label")
        it.setAttribute("aria-label", if (en) it.dataset.label else it.dataset.original)
    }
    id("lang").querySelector("span").textContent = if (en) "中文" else "EN"
    id("lang").setAttribute("aria-label", if (en) "切换至中文" else "Switch to English")
}

private fun platform(key: String) {
    each("[data-platform]") {
        val selected = it.dataset.platform == key
        it.setAttribute("aria-pressed", selected.toString())
        id(it.getAttribute("aria-controls")).hidden = !selected
    }
}

private var timer: dynamic = null
private fun notifyUser(message: String) {
    val bar = id("snack")
    bar.textContent = message
    bar.classList.add("shown")
    window.clearTimeout(timer)
    timer = window.setTimeout({ bar.classList.remove("shown") }, 2300)
}

private fun copy(button: dynamic) {
    val code = button.parentElement.querySelector("code")
    fun manual() {
        val range = document.createRange()
        range.selectNodeContents(code)
        val selection = window.getSelection()
        selection.removeAllRanges()
        selection.addRange(range)
        notifyUser(if (english) "Text selected. Copy it manually." else "已选中文本，请手动复制")
    }
    fun success() {
        notifyUser(if (english) "Copied to clipboard" else "已复制到剪贴板")
        val glyph = button.querySelector("use")
        glyph.setAttribute("href","#i-check")
        window.setTimeout({ glyph.setAttribute("href","#i-copy") }, 1800)
    }
    try {
        if (navigator.clipboard == null) manual()
        else navigator.clipboard.writeText(code.textContent).then({ success() }, { manual() })
    } catch (_: Throwable) { manual() }
}

private fun markSection() {
    var active = "#repositories"
    each("main section[id]") {
        if (it.getBoundingClientRect().top <= 120) active = "#" + it.id
    }
    if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 3) {
        // Both final sections can fit on the same screen.
        active = if (window.location.hash == "#trust" && id("trust").getBoundingClientRect().top >= 0)
            "#trust" else "#docs"
    }
    each("nav a") {
        if (it.hash == active) it.setAttribute("aria-current","location")
        else it.removeAttribute("aria-current")
    }
}

fun main() {
    val root = document.documentElement
    val dark = window.matchMedia("(prefers-color-scheme: dark)")
    fun applyTheme() {
        root.dataset.theme = preference("theme") ?: if (dark.matches) "dark" else "light"
    }
    applyTheme()
    if (dark.addEventListener != null) dark.addEventListener("change", { applyTheme() })
    id("theme").onclick = {
        val choice = if (root.dataset.theme == "dark") "light" else "dark"
        root.dataset.theme = choice
        remember("theme", choice)
    }
    language(preference("language") == "en")
    id("lang").onclick = {
        language(!english)
        remember("language", if (english) "en" else "zh")
    }
    val saved = preference("platform")
    platform(if (saved == "debian" || saved == "arch") saved else "termux")
    each("[data-platform]") { button ->
        button.onclick = {
            platform(button.dataset.platform)
            remember("platform", button.dataset.platform)
            markSection()
        }
    }
    each(".copy") { button -> button.onclick = { copy(button) } }
    window.addEventListener("scroll", { markSection() })
    window.addEventListener("hashchange", { markSection() })
    window.addEventListener("resize", { markSection() })
    markSection()
    root.classList.add("ready")
}
