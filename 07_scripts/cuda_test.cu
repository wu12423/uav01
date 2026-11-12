#include <cstdio>

__global__ void hello()
{
    printf("Hello from GPU\n");
}

int main()
{
    hello<<<1, 1>>>();
    cudaError_t err = cudaDeviceSynchronize();
    printf("cudaDeviceSynchronize: %s\n", cudaGetErrorString(err));
    return 0;
}
