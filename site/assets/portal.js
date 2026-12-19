//region block: polyfills
(function () {
  if (typeof globalThis === 'object')
    return;
  Object.defineProperty(Object.prototype, '__magic__', {get: function () {
    return this;
  }, configurable: true});
  __magic__.globalThis = __magic__;
  delete Object.prototype.__magic__;
}());
//endregion
(function (factory) {
  if (typeof define === 'function' && define.amd)
    define(['exports'], factory);
  else if (typeof exports === 'object')
    factory(module.exports);
  else
    globalThis.portal = factory(typeof portal === 'undefined' ? {} : portal);
}(function (_) {
  'use strict';
  //region block: pre-declaration
  initMetadataForObject(Unit, 'Unit');
  //endregion
  function implement(interfaces) {
    var maxSize = 1;
    var masks = [];
    var inductionVariable = 0;
    var last = interfaces.length;
    while (inductionVariable < last) {
      var i = interfaces[inductionVariable];
      inductionVariable = inductionVariable + 1 | 0;
      var currentSize = maxSize;
      var tmp0_elvis_lhs = i.prototype.$imask$;
      var imask = tmp0_elvis_lhs == null ? i.$imask$ : tmp0_elvis_lhs;
      if (!(imask == null)) {
        masks.push(imask);
        currentSize = imask.length;
      }
      var iid = i.$metadata$.iid;
      var tmp;
      if (iid == null) {
        tmp = null;
      } else {
        // Inline function 'kotlin.let' call
        tmp = bitMaskWith(iid);
      }
      var iidImask = tmp;
      if (!(iidImask == null)) {
        masks.push(iidImask);
        currentSize = Math.max(currentSize, iidImask.length);
      }
      if (currentSize > maxSize) {
        maxSize = currentSize;
      }
    }
    return compositeBitMask(maxSize, masks);
  }
  function bitMaskWith(activeBit) {
    var numberIndex = activeBit >> 5;
    var intArray = new Int32Array(numberIndex + 1 | 0);
    var positionInNumber = activeBit & 31;
    var numberWithSettledBit = 1 << positionInNumber;
    intArray[numberIndex] = intArray[numberIndex] | numberWithSettledBit;
    return intArray;
  }
  function compositeBitMask(capacity, masks) {
    var tmp = 0;
    var tmp_0 = new Int32Array(capacity);
    while (tmp < capacity) {
      var tmp_1 = tmp;
      var result = 0;
      var inductionVariable = 0;
      var last = masks.length;
      while (inductionVariable < last) {
        var mask = masks[inductionVariable];
        inductionVariable = inductionVariable + 1 | 0;
        if (tmp_1 < mask.length) {
          result = result | mask[tmp_1];
        }
      }
      tmp_0[tmp_1] = result;
      tmp = tmp + 1 | 0;
    }
    return tmp_0;
  }
  function objectCreate(proto) {
    proto = proto === VOID ? null : proto;
    return Object.create(proto);
  }
  function defineProp(obj, name, getter, setter, enumerable) {
    return Object.defineProperty(obj, name, {configurable: true, get: getter, set: setter, enumerable: enumerable});
  }
  function equals(obj1, obj2) {
    if (obj1 == null) {
      return obj2 == null;
    }
    if (obj2 == null) {
      return false;
    }
    if (typeof obj1 === 'object' && typeof obj1.equals === 'function') {
      return obj1.equals(obj2);
    }
    if (obj1 !== obj1) {
      return obj2 !== obj2;
    }
    if (typeof obj1 === 'number' && typeof obj2 === 'number') {
      var tmp;
      if (obj1 === obj2) {
        var tmp_0;
        if (obj1 !== 0) {
          tmp_0 = true;
        } else {
          // Inline function 'kotlin.js.asDynamic' call
          var tmp_1 = 1 / obj1;
          // Inline function 'kotlin.js.asDynamic' call
          tmp_0 = tmp_1 === 1 / obj2;
        }
        tmp = tmp_0;
      } else {
        tmp = false;
      }
      return tmp;
    }
    return obj1 === obj2;
  }
  function protoOf(constructor) {
    return constructor.prototype;
  }
  function createMetadata(kind, name, defaultConstructor, associatedObjectKey, associatedObjects, suspendArity) {
    var undef = VOID;
    var iid = kind === 'interface' ? generateInterfaceId() : VOID;
    return {kind: kind, simpleName: name, associatedObjectKey: associatedObjectKey, associatedObjects: associatedObjects, suspendArity: suspendArity, $kClass$: undef, defaultConstructor: defaultConstructor, iid: iid};
  }
  function generateInterfaceId() {
    if (globalInterfaceId === VOID) {
      globalInterfaceId = 0;
    }
    // Inline function 'kotlin.js.unsafeCast' call
    globalInterfaceId = globalInterfaceId + 1 | 0;
    // Inline function 'kotlin.js.unsafeCast' call
    return globalInterfaceId;
  }
  var globalInterfaceId;
  function initMetadataForClass(ctor, name, defaultConstructor, parent, interfaces, suspendArity, associatedObjectKey, associatedObjects) {
    var kind = 'class';
    initMetadataFor(kind, ctor, name, defaultConstructor, parent, interfaces, suspendArity, associatedObjectKey, associatedObjects);
  }
  function initMetadataFor(kind, ctor, name, defaultConstructor, parent, interfaces, suspendArity, associatedObjectKey, associatedObjects) {
    if (!(parent == null)) {
      ctor.prototype = Object.create(parent.prototype);
      ctor.prototype.constructor = ctor;
    }
    var metadata = createMetadata(kind, name, defaultConstructor, associatedObjectKey, associatedObjects, suspendArity);
    ctor.$metadata$ = metadata;
    if (!(interfaces == null)) {
      var receiver = !equals(metadata.iid, VOID) ? ctor : ctor.prototype;
      receiver.$imask$ = implement(interfaces);
    }
  }
  function initMetadataForObject(ctor, name, defaultConstructor, parent, interfaces, suspendArity, associatedObjectKey, associatedObjects) {
    var kind = 'object';
    initMetadataFor(kind, ctor, name, defaultConstructor, parent, interfaces, suspendArity, associatedObjectKey, associatedObjects);
  }
  function initMetadataForLambda(ctor, parent, interfaces, suspendArity) {
    initMetadataForClass(ctor, 'Lambda', VOID, parent, interfaces, suspendArity, VOID, VOID);
  }
  function initMetadataForCoroutine(ctor, parent, interfaces, suspendArity) {
    initMetadataForClass(ctor, 'Coroutine', VOID, parent, interfaces, suspendArity, VOID, VOID);
  }
  function initMetadataForFunctionReference(ctor, parent, interfaces, suspendArity) {
    initMetadataForClass(ctor, 'FunctionReference', VOID, parent, interfaces, suspendArity, VOID, VOID);
  }
  function initMetadataForCompanion(ctor, parent, interfaces, suspendArity) {
    initMetadataForObject(ctor, 'Companion', VOID, parent, interfaces, suspendArity, VOID, VOID);
  }
  function get_VOID() {
    _init_properties_void_kt__3zg9as();
    return VOID;
  }
  var VOID;
  var properties_initialized_void_kt_e4ret2;
  function _init_properties_void_kt__3zg9as() {
    if (!properties_initialized_void_kt_e4ret2) {
      properties_initialized_void_kt_e4ret2 = true;
      VOID = void 0;
    }
  }
  function Unit() {
  }
  protoOf(Unit).toString = function () {
    return 'kotlin.Unit';
  };
  var Unit_instance;
  function Unit_getInstance() {
    return Unit_instance;
  }
  var english;
  var timer;
  function id(key) {
    return document.getElementById(key);
  }
  function each(selector, action) {
    document.querySelectorAll(selector).forEach(action);
  }
  function preference(key) {
    var tmp;
    try {
      tmp = window.localStorage.getItem('apkm-' + key);
    } catch ($p) {
      var tmp_0;
      if ($p instanceof Error) {
        var _unused_var__etf5q3 = $p;
        tmp_0 = null;
      } else {
        throw $p;
      }
      tmp = tmp_0;
    }
    return tmp;
  }
  function remember(key, value) {
    try {
      window.localStorage.setItem('apkm-' + key, value);
    } catch ($p) {
      if ($p instanceof Error) {
        var _unused_var__etf5q3 = $p;
      } else {
        throw $p;
      }
    }
  }
  function language(en) {
    english = en;
    document.documentElement.lang = en ? 'en' : 'zh-CN';
    document.title = en ? 'APKM \xB7 Android package manager' : 'APKM \xB7 Android \u5E94\u7528\u5305\u7BA1\u7406\u5668';
    each('[data-en]', language$lambda(en));
    each('[data-label]', language$lambda_0(en));
    id('lang').querySelector('span').textContent = en ? '\u4E2D\u6587' : 'EN';
    id('lang').setAttribute('aria-label', en ? '\u5207\u6362\u81F3\u4E2D\u6587' : 'Switch to English');
  }
  function platform(key) {
    each('[data-platform]', platform$lambda(key));
  }
  function notifyUser(message) {
    var bar = id('snack');
    bar.textContent = message;
    bar.classList.add('shown');
    window.clearTimeout(timer);
    timer = window.setTimeout(notifyUser$lambda(bar), 2300);
  }
  function copy(button) {
    var code = button.parentElement.querySelector('code');
    try {
      if (navigator.clipboard == null) {
        copy$manual(code);
      } else {
        var tmp = copy$lambda(button);
        navigator.clipboard.writeText(code.textContent).then(tmp, copy$lambda_0(code));
      }
    } catch ($p) {
      if ($p instanceof Error) {
        var _unused_var__etf5q3 = $p;
        copy$manual(code);
      } else {
        throw $p;
      }
    }
  }
  function markSection() {
    var active = {_v: '#repositories'};
    each('main section[id]', markSection$lambda(active));
    if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 3) {
      active._v = window.location.hash == '#trust' && id('trust').getBoundingClientRect().top >= 0 ? '#trust' : '#docs';
    }
    each('nav a', markSection$lambda_0(active));
  }
  function main() {
    var root = document.documentElement;
    var dark = window.matchMedia('(prefers-color-scheme: dark)');
    main$applyTheme(root, dark);
    if (dark.addEventListener != null) {
      dark.addEventListener('change', main$lambda(root, dark));
    }
    id('theme').onclick = main$lambda_0(root);
    language(preference('language') === 'en');
    id('lang').onclick = main$lambda_1;
    var saved = preference('platform');
    platform(saved === 'debian' || saved === 'arch' ? saved : 'termux');
    each('[data-platform]', main$lambda_2);
    each('.copy', main$lambda_3);
    window.addEventListener('scroll', main$lambda_4);
    window.addEventListener('hashchange', main$lambda_5);
    window.addEventListener('resize', main$lambda_6);
    markSection();
    root.classList.add('ready');
  }
  function copy$manual(code) {
    var range = document.createRange();
    range.selectNodeContents(code);
    var selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    notifyUser(english ? 'Text selected. Copy it manually.' : '\u5DF2\u9009\u4E2D\u6587\u672C\uFF0C\u8BF7\u624B\u52A8\u590D\u5236');
  }
  function copy$success($button) {
    notifyUser(english ? 'Copied to clipboard' : '\u5DF2\u590D\u5236\u5230\u526A\u8D34\u677F');
    var glyph = $button.querySelector('use');
    glyph.setAttribute('href', '#i-check');
    window.setTimeout(copy$success$lambda(glyph), 1800);
  }
  function main$applyTheme(root, dark) {
    var tmp0_elvis_lhs = preference('theme');
    root.dataset.theme = tmp0_elvis_lhs == null ? dark.matches ? 'dark' : 'light' : tmp0_elvis_lhs;
  }
  function language$lambda($en) {
    return function (it) {
      if (it.dataset.zh == null)
        it.dataset.zh = it.textContent;
      it.textContent = $en ? it.dataset.en : it.dataset.zh;
      return Unit_instance;
    };
  }
  function language$lambda_0($en) {
    return function (it) {
      if (it.dataset.original == null)
        it.dataset.original = it.getAttribute('aria-label');
      it.setAttribute('aria-label', $en ? it.dataset.label : it.dataset.original);
      return Unit_instance;
    };
  }
  function platform$lambda($key) {
    return function (it) {
      var selected = it.dataset.platform == $key;
      it.setAttribute('aria-pressed', selected.toString());
      id(it.getAttribute('aria-controls')).hidden = !selected;
      return Unit_instance;
    };
  }
  function notifyUser$lambda($bar) {
    return function () {
      return $bar.classList.remove('shown');
    };
  }
  function copy$lambda($button) {
    return function () {
      copy$success($button);
      return Unit_instance;
    };
  }
  function copy$lambda_0($code) {
    return function () {
      copy$manual($code);
      return Unit_instance;
    };
  }
  function markSection$lambda($active) {
    return function (it) {
      var tmp;
      if (it.getBoundingClientRect().top <= 120) {
        $active._v = '#' + it.id;
        tmp = Unit_instance;
      }
      return Unit_instance;
    };
  }
  function markSection$lambda_0($active) {
    return function (it) {
      var tmp;
      if (it.hash == $active._v) {
        it.setAttribute('aria-current', 'location');
        tmp = Unit_instance;
      } else {
        it.removeAttribute('aria-current');
        tmp = Unit_instance;
      }
      return Unit_instance;
    };
  }
  function main$lambda($root, $dark) {
    return function () {
      main$applyTheme($root, $dark);
      return Unit_instance;
    };
  }
  function main$lambda_0($root) {
    return function () {
      var choice = $root.dataset.theme == 'dark' ? 'light' : 'dark';
      $root.dataset.theme = choice;
      remember('theme', choice);
      return Unit_instance;
    };
  }
  function main$lambda_1() {
    language(!english);
    remember('language', english ? 'en' : 'zh');
    return Unit_instance;
  }
  function main$lambda_2(button) {
    button.onclick = main$lambda$lambda(button);
    return Unit_instance;
  }
  function main$lambda$lambda($button) {
    return function () {
      platform($button.dataset.platform);
      remember('platform', $button.dataset.platform);
      markSection();
      return Unit_instance;
    };
  }
  function main$lambda_3(button) {
    button.onclick = main$lambda$lambda_0(button);
    return Unit_instance;
  }
  function main$lambda$lambda_0($button) {
    return function () {
      copy($button);
      return Unit_instance;
    };
  }
  function main$lambda_4() {
    markSection();
    return Unit_instance;
  }
  function main$lambda_5() {
    markSection();
    return Unit_instance;
  }
  function main$lambda_6() {
    markSection();
    return Unit_instance;
  }
  function copy$success$lambda($glyph) {
    return function () {
      return $glyph.setAttribute('href', '#i-copy');
    };
  }
  function mainWrapper() {
    main();
  }
  //region block: init
  Unit_instance = new Unit();
  english = false;
  timer = null;
  //endregion
  mainWrapper();
  return _;
}));
