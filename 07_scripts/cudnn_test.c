#include <cudnn.h>
#include <stdio.h>

int main()
{
    printf("cudnn version: %d.%d.%d\n", CUDNN_MAJOR, CUDNN_MINOR, CUDNN_PATCHLEVEL);

    cudnnHandle_t handle;
    cudnnStatus_t status = cudnnCreate(&handle);
    printf("cudnnCreate: %s\n", cudnnGetErrorString(status));
    cudnnDestroy(handle);
    return 0;
}
