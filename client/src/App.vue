```vue
<template>
  <div class="app">
    <iframe
      src="./drawio/index.html?lang=zh"
      class="drawio-editor"
      title="Draw.io 编辑器"
    ></iframe>
  </div>
</template>

<script setup>
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  width: 100%;
  height: 100%;
  overflow: hidden;
}

.app {
  width: 100%;
  height: 100vh;
}

.drawio-editor {
  display: block;
  width: 100%;
  height: 100%;
  border: none;
}
</style>
```