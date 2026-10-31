#define IPC_BUFFER_R 1
#define IPC_BUFFER_W 2
#define IPC_MakeHeader(cmd,n,t) (((cmd)<<16)|((n)<<6)|(t))
#define IPC_Desc_Buffer(n,mode) (((n)<<4)|((mode)<<1)|8)
