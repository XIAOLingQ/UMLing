
const { defineConfig } = require('@vue/cli-service')

module.exports = defineConfig({
  transpileDependencies: true,

  // 打包后使用相对路径，适配 Electron 本地文件加载
  publicPath: './',

  // 开发服务器配置
  devServer: {
    host: 'localhost',
    port: 5173
  }
})
