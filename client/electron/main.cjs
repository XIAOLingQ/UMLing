
const { app, BrowserWindow } = require('electron')
const path = require('path')

console.log('Electron 主进程启动')

function createWindow() {
  console.log('正在创建窗口')

  const win = new BrowserWindow({
    width: 1400,
    height: 900,
    show: true,
    title: 'UMLing',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false
    }
  })

  win.webContents.on('did-finish-load', () => {
    console.log('Vue 页面加载成功')
  })

  win.webContents.on('did-fail-load', (event, code, desc) => {
    console.error('页面加载失败:', code, desc)
  })

  win.loadURL('http://localhost:5173')
}

app.whenReady().then(() => {
  console.log('Electron 已就绪')
  createWindow()
})

app.on('window-all-closed', () => {
  console.log('所有窗口已关闭')
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('will-quit', () => {
  console.log('Electron 即将退出')
})
